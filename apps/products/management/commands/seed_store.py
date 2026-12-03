import json
import os
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.accounts.models import Address, CustomerProfile, User, UserPreference
from apps.dashboard.models import AISettings, Coupon, FlashSale, PromotionalBanner
from apps.loyalty.models import LoyaltyTransaction, RewardRule
from apps.loyalty.services import award_points, ensure_loyalty_account
from apps.orders.models import Invoice, Order, OrderItem, Shipment
from apps.products.models import Brand, Category, Inventory, Product, ProductImage, ProductVariant
from apps.recommendations.models import UserProductInteraction
from apps.reviews.models import ProductAnswer, ProductQuestion, Review
from apps.support.models import FAQ, SupportConfiguration


CATEGORY_META = {
    "laptops": ("Laptops & Computing", "laptop", 1, "categories/laptops.webp"),
    "mobile-accessories": ("Audio & Mobile Gear", "headphones", 2, "categories/mobile-accessories.webp"),
    "smartphones": ("Smartphones", "smartphone", 3, "categories/smartphones.webp"),
    "tablets": ("Tablets & E-Readers", "tablet", 4, "categories/tablets.webp"),
    "mens-shoes": ("Sneakers & Footwear", "footprints", 5, "categories/mens-shoes.webp"),
    "mens-watches": ("Luxury & Smart Watches", "watch", 6, "categories/mens-watches.webp"),
    "womens-watches": ("Women's Timepieces", "clock", 7, "categories/womens-watches.webp"),
    "womens-bags": ("Bags & Carry", "shopping-bag", 8, "categories/womens-bags.webp"),
    "sunglasses": ("Eyewear & Sunglasses", "glasses", 9, "categories/sunglasses.webp"),
    "skin-care": ("Skincare & Wellness", "sparkles", 10, "categories/skin-care.webp"),
    "fragrances": ("Botanical Fragrances", "wind", 11, "categories/fragrances.webp"),
    "home-decoration": ("Home & Workspace", "home", 12, "categories/home-decoration.webp"),
}


class Command(BaseCommand):
    help = "Seed database with authentic real-world product photography catalog, single admin account, coupons, and FAQs."

    def add_arguments(self, parser):
        parser.add_argument(
            "--with-demo",
            action="store_true",
            help="Also seed a sample customer account, historical order, review, and Q&A (used for automated tests).",
        )

    def handle(self, *args, **options):
        with_demo = bool(options.get("with_demo"))
        manifest_path = Path(settings.MEDIA_ROOT) / "catalog_media.json"
        if not manifest_path.exists():
            self.stderr.write("media/catalog_media.json not found.")
            return

        data = json.loads(manifest_path.read_text(encoding="utf-8"))
        products_data = data.get("products", [])

        # 1. Optional Env-Configured Admin ID (Zero hardcoded passwords in source code)
        admin_email = os.environ.get("ADMIN_EMAIL", "").strip()
        admin_pw = os.environ.get("ADMIN_PASSWORD", "").strip()
        if admin_email and admin_pw:
            admin_user, created = User.objects.get_or_create(
                email=admin_email,
                defaults={
                    "username": admin_email.split("@")[0],
                    "first_name": "Store",
                    "last_name": "Administrator",
                    "is_staff": True,
                    "is_superuser": True,
                    "is_email_verified": True,
                },
            )
            if created:
                admin_user.set_password(admin_pw)
                admin_user.save()
            CustomerProfile.objects.get_or_create(user=admin_user)
            ensure_loyalty_account(admin_user)

        # 2. Seed Categories, Brands, Products, Images, Variants, Inventory
        created_products = []
        for idx, item in enumerate(products_data):
            cat_key = item["category"]
            cat_name, icon, order, cat_img = CATEGORY_META.get(cat_key, (cat_key.replace("-", " ").title(), "sparkles", 99, ""))
            category, _ = Category.objects.get_or_create(
                name=cat_name,
                defaults={"icon_name": icon, "display_order": order, "is_featured": order <= 8},
            )
            if cat_img and (Path(settings.MEDIA_ROOT) / cat_img).exists():
                category.image = cat_img
                category.save(update_fields=["image"])
            elif not category.image and item.get("images"):
                category.image = item["images"][0]["local_path"]
                category.save(update_fields=["image"])
            brand_name = (item.get("brand") or "AlphaMart Essentials").strip()
            brand, _ = Brand.objects.get_or_create(name=brand_name)

            # Convert USD sample price cleanly to realistic INR catalog pricing
            raw_inr = Decimal(str(round(float(item["price_usd"]) * 82)))
            # Keep budget-friendly categories approachable under ₹2,000 for budget assistant testing
            if cat_key in ("skin-care", "sunglasses", "home-decoration") and raw_inr > Decimal("1899"):
                raw_inr = Decimal("1499.00")
            orig_price = max(Decimal("499.00"), raw_inr)
            disc_pct = Decimal(str(min(max(float(item.get("discount_pct", 12)), 5), 40)))
            disc_price = (orig_price * (Decimal("100") - disc_pct) / Decimal("100")).quantize(Decimal("1."))

            product, p_created = Product.objects.get_or_create(
                sku=item["sku"],
                defaults={
                    "title": item["title"],
                    "category": category,
                    "brand": brand,
                    "short_description": item["description"][:220],
                    "description": item["description"],
                    "original_price": orig_price,
                    "discounted_price": disc_price,
                    "tags": item.get("tags", []),
                    "specifications": {
                        "Weight": f"{item.get('weight', 1)} kg",
                        "Warranty": item.get("warranty", "1 Year Warranty"),
                        "Dispatch": item.get("shipping", "1-2 Business Days"),
                    },
                    "shipping_info": item.get("shipping", "Free express delivery above ₹999"),
                    "return_policy": item.get("return_policy", "30-day hassle-free returns"),
                    "warranty_info": item.get("warranty", "1-year brand warranty"),
                    "average_rating": Decimal(str(round(float(item.get("rating", 4.5)), 2))),
                    "review_count": 3 + (idx % 7),
                    "view_count": 45 + (idx * 7),
                    "purchase_count": 12 + (idx * 3),
                    "is_featured": idx % 4 == 0,
                    "is_trending": idx % 3 == 0,
                    "is_best_seller": idx % 2 == 0,
                    "is_new_arrival": idx >= len(products_data) - 10,
                },
            )
            created_products.append(product)

            # Always refresh product images from verified catalog_media.json
            if item.get("images"):
                product.images.all().delete()
                for img_idx, img_info in enumerate(item.get("images", [])):
                    ProductImage.objects.create(
                        product=product,
                        image=img_info["local_path"],
                        alt_text=product.title,
                        is_primary=(img_idx == 0),
                        display_order=img_idx,
                    )

            if p_created:

                stock_qty = int(item.get("stock", 25))
                if cat_key == "mens-shoes":
                    variants = [("Mint Edition / UK 8", "Mint", "#22C55E", "UK 8", stock_qty // 2), ("Sky Slate / UK 9", "Sky Blue", "#38BDF8", "UK 9", stock_qty // 2)]
                elif cat_key in ("laptops", "smartphones", "tablets"):
                    variants = [("128GB / Silver", "Silver", "#CBD5E1", "128GB", stock_qty // 2), ("256GB / Graphite", "Graphite", "#334155", "256GB", stock_qty // 2)]
                else:
                    variants = [("Standard / Emerald", "Emerald", "#16A34A", "Standard", stock_qty // 2 + 5), ("Standard / Sky", "Sky Blue", "#38BDF8", "Standard", stock_qty // 2 + 5)]

                for name, color, hex_c, size, st in variants:
                    ProductVariant.objects.get_or_create(
                        product=product,
                        color=color,
                        size=size,
                        defaults={"name": name, "color_hex": hex_c, "stock": max(st, 6)},
                    )

                inv, _ = Inventory.objects.get_or_create(product=product)
                inv.sync_from_variants()

        # 3. Coupons, Flash Sale, Banners, Loyalty Rule, Support Config, AI Settings
        Coupon.objects.get_or_create(
            code="WELCOME15",
            defaults={
                "description": "15% off orders ₹999+ (max ₹1,500)",
                "discount_type": Coupon.TYPE_PERCENT,
                "discount_value": Decimal("15.00"),
                "min_order_amount": Decimal("999.00"),
                "max_discount_amount": Decimal("1500.00"),
            },
        )
        Coupon.objects.get_or_create(
            code="GREEN500",
            defaults={
                "description": "Flat ₹500 off orders ₹2,999+",
                "discount_type": Coupon.TYPE_FIXED,
                "discount_value": Decimal("500.00"),
                "min_order_amount": Decimal("2999.00"),
            },
        )

        if created_products:
            fs, _ = FlashSale.objects.get_or_create(
                title="Verdant Weekend Flash Drop",
                defaults={
                    "subtitle": "Limited-time savings across curated tech, lifestyle, and wellness.",
                    "discount_badge": "UP TO 35% OFF",
                    "ends_at": timezone.now() + timedelta(hours=48),
                    "is_active": True,
                },
            )
            fs.products.set(created_products[:6])

        PromotionalBanner.objects.get_or_create(
            title="AI-Matched Essentials Under ₹2,000",
            defaults={"subtitle": "Skincare, eyewear, and workspace gear curated for value.", "cta_url": "/products/?max_price=2000"},
        )

        RewardRule.objects.get_or_create(name="Default Program")
        SupportConfiguration.get_active()
        AISettings.get_active()

        # 4. Seed FAQs
        faqs = [
            ("Orders", "How do I track my order in real time?", "Open My Account -> Orders and click Track on any order to see the 7-stage visual fulfillment timeline and courier tracking ID."),
            ("Shipping", "When is delivery free?", "Standard delivery is free on all orders above ₹999. Express 1-2 day priority delivery is available for ₹149."),
            ("Payments", "Which payment methods are supported?", "We support Razorpay (UPI, cards, netbanking), Stripe international cards, and Cash on Delivery."),
            ("Returns", "What is your return and refund policy?", "Eligible delivered items can be returned within 30 days directly from your order details page."),
            ("AI", "How does the AI shopping assistant work?", "Our AI assistant searches verified live inventory, compares specifications, and respects your privacy preference."),
            ("Loyalty", "How do loyalty points work?", "Earn 5 points per ₹100 spent and redeem points directly inside your shopping cart."),
        ]
        for idx, (cat, q, a) in enumerate(faqs):
            FAQ.objects.get_or_create(question=q, defaults={"category": cat, "answer": a, "display_order": idx})

        self.stdout.write(self.style.SUCCESS(f"Seeded {len(created_products)} real products, categories, coupons, and FAQs."))
