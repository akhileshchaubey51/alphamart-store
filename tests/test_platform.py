import hashlib
import hmac
import json
import re
from decimal import Decimal

from django.conf import settings
from django.core import mail
from django.core.management import call_command
from django.test import Client, TestCase, override_settings

from apps.accounts.models import CustomerProfile, User, UserPreference
from apps.loyalty.models import LoyaltyAccount, LoyaltyTransaction
from apps.loyalty.services import ensure_loyalty_account
from apps.orders.models import Order, OrderItem
from apps.payments.services import verify_razorpay_signature
from apps.products.models import Inventory, Product


class FullPlatformIntegrationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_store")
        cls.admin_user = User.objects.create_superuser(
            username="test_admin",
            email="test_admin@example.com",
            password="TestAdminPassword99",
            first_name="Admin",
            is_email_verified=True,
        )
        cls.cust_user = User.objects.create_user(
            username="test_customer",
            email="test_customer@example.com",
            password="TestCustomerPassword99",
            first_name="TestBuyer",
            phone="9811122233",
            is_email_verified=True,
        )
        CustomerProfile.objects.get_or_create(user=cls.cust_user)
        UserPreference.objects.get_or_create(user=cls.cust_user)
        ensure_loyalty_account(cls.cust_user)

        purchased_item = Product.objects.filter(is_active=True).first()
        ord_obj = Order.objects.create(
            user=cls.cust_user,
            customer_name="TestBuyer",
            customer_email=cls.cust_user.email,
            customer_phone=cls.cust_user.phone,
            shipping_address={"line1": "42 Test Road", "city": "Bengaluru", "state": "KA", "postal_code": "560038", "country": "India"},
            payment_status="Paid",
            status=Order.STATUS_DELIVERED,
            subtotal=purchased_item.discounted_price,
            shipping_amount=Decimal("0.00"),
            tax_amount=Decimal("0.00"),
            total_amount=purchased_item.discounted_price,
        )
        OrderItem.objects.create(
            order=ord_obj,
            product=purchased_item,
            product_title=purchased_item.title,
            sku=purchased_item.sku,
            unit_price=purchased_item.discounted_price,
            quantity=1,
            line_total=purchased_item.discounted_price,
        )

    def setUp(self):
        self.client = Client()
        self.customer = self.cust_user
        self.admin = self.admin_user
        self.product = Product.objects.filter(is_active=True).first()
        self.other_product = (
            Product.objects.filter(is_active=True)
            .exclude(orderitem__order__user=self.customer)
            .exclude(pk=self.product.pk)
            .first()
        )
        self.purchased_product = Product.objects.filter(orderitem__order__user=self.customer).first()

    def test_public_pages_render_cleanly(self):
        for url in [
            "/",
            "/products/",
            f"/products/{self.product.slug}/",
            "/faq/",
            "/about/",
            "/contact/",
            "/privacy-policy/",
            "/terms/",
            "/return-policy/",
            "/sitemap.xml",
            "/robots.txt",
        ]:
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 200, f"Failed on {url}")

        # Shopping actions require authentication
        for protected_url in ["/cart/", "/wishlist/", "/compare/", "/checkout/", "/orders/"]:
            resp = self.client.get(protected_url)
            self.assertEqual(resp.status_code, 302, f"Expected login redirect for {protected_url}")
            self.assertIn("/account/login/", resp.url)

        self.client.force_login(self.customer)
        for protected_url in ["/cart/", "/wishlist/", "/compare/", "/checkout/"]:
            resp = self.client.get(protected_url)
            self.assertEqual(resp.status_code, 200, f"Authenticated failed on {protected_url}")

    def test_auth_register_referral_login_logout(self):
        referrer_profile = CustomerProfile.objects.get(user=self.customer)
        before_pts = LoyaltyAccount.objects.get(user=self.customer).points_balance

        # Invalid email without '@' rejected
        bad_email = self.client.post(
            "/api/auth/register/",
            data=json.dumps({"email": "notanemail", "phone": "9876501234", "password": "StrongPassword123", "first_name": "Rohan"}),
            content_type="application/json",
        )
        self.assertEqual(bad_email.status_code, 400)

        # Invalid 9-digit phone rejected (must be strictly 10 digits)
        bad_phone = self.client.post(
            "/api/auth/register/",
            data=json.dumps({"email": "newbuyer@example.com", "phone": "987654321", "password": "StrongPassword123", "first_name": "Rohan"}),
            content_type="application/json",
        )
        self.assertEqual(bad_phone.status_code, 400)

        # Valid registration immediately activates account, awards referral bonus, and logs user in without OTP
        resp = self.client.post(
            "/api/auth/register/",
            data=json.dumps({
                "email": "newbuyer@example.com",
                "phone": "9876501234",
                "password": "StrongPassword123",
                "first_name": "Rohan",
                "referral_code": referrer_profile.referral_code,
            }),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 201)
        new_user = User.objects.get(email="newbuyer@example.com")
        self.assertTrue(new_user.is_email_verified)
        self.assertEqual(LoyaltyAccount.objects.get(user=self.customer).points_balance, before_pts + 200)
        self.assertGreater(LoyaltyAccount.objects.get(user=new_user).points_balance, 0)

        self.assertEqual(self.client.post("/api/auth/logout/").status_code, 200)
        login_resp = self.client.post(
            "/api/auth/login/",
            data=json.dumps({"email": "newbuyer@example.com", "password": "StrongPassword123"}),
            content_type="application/json",
        )
        self.assertEqual(login_resp.status_code, 200)

        # Password reset via registered email + 10-digit phone (no OTP)
        fp_req = self.client.post(
            "/api/auth/password-reset/",
            data=json.dumps({"email": "newbuyer@example.com", "phone": "9876501234", "new_password": "NewStrongPassword99"}),
            content_type="application/json",
        )
        self.assertEqual(fp_req.status_code, 200)
        self.client.post("/api/auth/logout/")
        new_login = self.client.post(
            "/api/auth/login/",
            data=json.dumps({"email": "newbuyer@example.com", "password": "NewStrongPassword99"}),
            content_type="application/json",
        )
        self.assertEqual(new_login.status_code, 200)

    def test_product_search_and_filters(self):
        resp = self.client.get("/api/products/?max_price=2000&sort=price_asc")
        self.assertEqual(resp.status_code, 200)
        for item in resp.json()["results"]:
            self.assertLessEqual(Decimal(item["discounted_price"]), Decimal("2000"))

        search_resp = self.client.get(f"/api/products/search/?q={self.product.sku}")
        self.assertEqual(search_resp.status_code, 200)
        self.assertGreaterEqual(len(search_resp.json()["results"]), 1)

    def test_cart_stock_guard_and_coupon(self):
        # Anonymous shopping API actions must be blocked until login
        anon_add = self.client.post(
            "/api/cart/add/",
            data=json.dumps({"product_id": self.product.id, "quantity": 1}),
            content_type="application/json",
        )
        self.assertEqual(anon_add.status_code, 403)
        self.assertEqual(
            self.client.post("/api/wishlist/add/", data=json.dumps({"product_id": self.product.id}), content_type="application/json").status_code,
            403,
        )
        self.assertEqual(
            self.client.post("/api/assistant/chat/", data=json.dumps({"message": "hi"}), content_type="application/json").status_code,
            403,
        )

        self.client.force_login(self.customer)
        stock = self.product.total_stock
        over_resp = self.client.post(
            "/api/cart/add/",
            data=json.dumps({"product_id": self.product.id, "quantity": stock + 50}),
            content_type="application/json",
        )
        self.assertEqual(over_resp.status_code, 400)

        ok_resp = self.client.post(
            "/api/cart/add/",
            data=json.dumps({"product_id": self.product.id, "quantity": 1}),
            content_type="application/json",
        )
        self.assertEqual(ok_resp.status_code, 201)
        self.assertEqual(ok_resp.json()["item_count"], 1)

        cp_resp = self.client.post(
            "/api/cart/apply-coupon/",
            data=json.dumps({"code": "WELCOME15"}),
            content_type="application/json",
        )
        self.assertEqual(cp_resp.status_code, 200)

    def test_checkout_idempotency_inventory_decrement_and_cancel_restore(self):
        self.client.force_login(self.customer)
        initial_stock = self.other_product.total_stock

        self.client.post(
            "/api/cart/add/",
            data=json.dumps({"product_id": self.other_product.id, "quantity": 2}),
            content_type="application/json",
        )

        payload = {
            "idempotency_key": "idem-test-001",
            "customer_name": "Priya Sharma",
            "customer_email": self.customer.email,
            "customer_phone": "+919811122233",
            "shipping_address": {"line1": "42 MG Road", "city": "Bengaluru", "state": "KA", "postal_code": "560001"},
            "delivery_method": "standard",
            "payment_method": "razorpay",
        }
        r1 = self.client.post("/api/orders/create/", data=json.dumps(payload), content_type="application/json")
        self.assertEqual(r1.status_code, 201)
        ord_no = r1.json()["order"]["order_number"]

        # Duplicate idempotency key returns same order instead of double-charging
        r2 = self.client.post("/api/orders/create/", data=json.dumps(payload), content_type="application/json")
        self.assertEqual(r2.json()["order"]["order_number"], ord_no)

        self.other_product.refresh_from_db()
        self.assertEqual(self.other_product.total_stock, initial_stock - 2)

        # Payment sandbox verification: blocked when DEBUG=False (production security), allowed in DEBUG=True dev mode
        pay_init = self.client.post(
            "/api/payments/create/",
            data=json.dumps({"order_number": ord_no, "gateway": "razorpay"}),
            content_type="application/json",
        )
        self.assertEqual(pay_init.status_code, 201)
        gw_id = pay_init.json()["gateway_order_id"]

        prod_block = self.client.post(
            "/api/payments/verify/",
            data=json.dumps({"order_number": ord_no, "gateway": "razorpay", "gateway_order_id": gw_id, "simulate_success": True}),
            content_type="application/json",
        )
        self.assertEqual(prod_block.status_code, 400)

        with override_settings(DEBUG=True):
            ver = self.client.post(
                "/api/payments/verify/",
                data=json.dumps({"order_number": ord_no, "gateway": "razorpay", "gateway_order_id": gw_id, "simulate_success": True}),
                content_type="application/json",
            )
            self.assertEqual(ver.status_code, 200)
            self.assertTrue(ver.json()["verified"])

        # Invoice PDF download
        inv_resp = self.client.get(f"/orders/{ord_no}/invoice/")
        self.assertEqual(inv_resp.status_code, 200)
        self.assertEqual(inv_resp["Content-Type"], "application/pdf")

        # Cancel order restores stock
        cancel_resp = self.client.post(f"/api/orders/{ord_no}/cancel/", data=json.dumps({}), content_type="application/json")
        self.assertEqual(cancel_resp.status_code, 200)
        self.other_product.refresh_from_db()
        self.assertEqual(self.other_product.total_stock, initial_stock)

    def test_razorpay_hmac_signature_helper(self):
        secret = "rzp_secret_test"
        sig = hmac.new(secret.encode(), b"order_123|pay_456", hashlib.sha256).hexdigest()
        self.assertTrue(verify_razorpay_signature("order_123", "pay_456", sig, secret))
        self.assertFalse(verify_razorpay_signature("order_123", "pay_456", "tampered", secret))

    def test_ai_recommendations_and_assistant(self):
        for ep in [
            "/api/recommendations/",
            "/api/recommendations/trending/",
            f"/api/recommendations/similar/{self.product.id}/",
            f"/api/recommendations/frequently-bought/?product_id={self.product.id}",
            "/api/recommendations/budget/?max_budget=2000",
        ]:
            resp = self.client.get(ep)
            self.assertEqual(resp.status_code, 200, f"Failed endpoint {ep}")

        # Unauthenticated AI assistant chat is blocked until sign in
        anon_chat = self.client.post(
            "/api/assistant/chat/",
            data=json.dumps({"message": "Suggest a product under ₹2,000"}),
            content_type="application/json",
        )
        self.assertEqual(anon_chat.status_code, 403)

        # Authenticated AI assistant & budget query return verified DB products under 2000
        self.client.force_login(self.customer)
        chat = self.client.post(
            "/api/assistant/chat/",
            data=json.dumps({"message": "Suggest a product under ₹2,000"}),
            content_type="application/json",
        )
        self.assertEqual(chat.status_code, 200)
        self.assertGreaterEqual(len(chat.json()["products"]), 1)
        for p in chat.json()["products"]:
            self.assertLessEqual(Decimal(p["price"]), Decimal("2000"))

        # Authenticated order status returns real order info
        auth_order = self.client.post(
            "/api/assistant/chat/",
            data=json.dumps({"message": "Check my order status"}),
            content_type="application/json",
        )
        self.assertIn("VSK-", auth_order.json()["reply"])

    def test_verified_purchase_review_and_admin_rbac(self):
        # Customer did NOT purchase self.other_product -> must get 403
        self.client.force_login(self.customer)
        forbidden = self.client.post(
            f"/api/products/{self.other_product.id}/reviews/",
            data=json.dumps({"rating": 5, "title": "Fake", "comment": "Never bought"}),
            content_type="application/json",
        )
        self.assertEqual(forbidden.status_code, 403)

        # Customer DID purchase self.purchased_product -> allowed (201)
        allowed = self.client.post(
            f"/api/products/{self.purchased_product.id}/reviews/",
            data=json.dumps({"rating": 5, "title": "Verified Great", "comment": "Works wonderfully!"}),
            content_type="application/json",
        )
        self.assertEqual(allowed.status_code, 201)

        # Non-admin user cannot access admin analytics API
        self.assertEqual(self.client.get("/api/admin/analytics/").status_code, 403)

        # Admin user accesses admin dashboard & analytics
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get("/admin-dashboard/").status_code, 200)
        ana = self.client.get("/api/admin/analytics/")
        self.assertEqual(ana.status_code, 200)
        self.assertIn("kpis", ana.json())

        # Admin launches new category (Tables), brand, product, toggles flags, and creates flash sale
        cat_resp = self.client.post(
            "/api/admin/categories/create/",
            data=json.dumps({"name": "Tables & Desks"}),
            content_type="application/json",
        )
        self.assertEqual(cat_resp.status_code, 201)
        cat_id = cat_resp.json()["id"]

        brand_resp = self.client.post(
            "/api/admin/brands/create/",
            data=json.dumps({"name": "NordicCraft"}),
            content_type="application/json",
        )
        self.assertEqual(brand_resp.status_code, 201)
        brand_id = brand_resp.json()["id"]

        prod_resp = self.client.post(
            "/api/admin/products/save/",
            data=json.dumps({
                "title": "Solid Oak Study Table",
                "category_id": cat_id,
                "brand_id": brand_id,
                "original_price": 12999,
                "discounted_price": 9999,
                "stock": 18,
                "is_trending": True,
                "is_new_arrival": True,
            }),
            content_type="application/json",
        )
        self.assertEqual(prod_resp.status_code, 201)
        new_pid = prod_resp.json()["id"]

        flag_resp = self.client.post(
            f"/api/admin/products/{new_pid}/flags/",
            data=json.dumps({"is_best_seller": True, "stock": 22}),
            content_type="application/json",
        )
        self.assertEqual(flag_resp.status_code, 200)
        self.assertTrue(flag_resp.json()["is_best_seller"])
        self.assertEqual(flag_resp.json()["stock"], 22)

        fs_resp = self.client.post(
            "/api/admin/flash-sales/save/",
            data=json.dumps({
                "title": "Table & Workspace Sale",
                "discount_badge": "30% OFF",
                "duration_hours": 24,
                "product_ids": [new_pid],
            }),
            content_type="application/json",
        )
        self.assertEqual(fs_resp.status_code, 201)
        self.assertEqual(fs_resp.json()["product_count"], 1)
