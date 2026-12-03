from decimal import Decimal
from django.contrib.admin.views.decorators import staff_member_required
from django.db.models import Sum
from django.shortcuts import render

from apps.accounts.models import User
from apps.dashboard.models import AISettings, Coupon, FlashSale, PromotionalBanner
from apps.loyalty.models import RewardRule
from apps.orders.models import Order
from apps.products.models import Brand, Category, Inventory, Product
from apps.recommendations.models import ProductRecommendation
from apps.support.models import ContactMessage, FAQ, SupportConfiguration


@staff_member_required
def admin_dashboard_view(request):
    total_revenue = Order.objects.exclude(status=Order.STATUS_CANCELLED).aggregate(s=Sum("total_amount"))["s"] or Decimal("0.00")
    orders = Order.objects.select_related("user", "shipment").prefetch_related("items")[:25]
    products = Product.objects.filter(is_active=True).select_related("category", "brand", "inventory").prefetch_related("images").order_by("-created_at")[:60]
    low_stock_items = Inventory.objects.filter(quantity_available__lte=5).select_related("product")
    customers = User.objects.filter(is_staff=False).select_related("profile", "loyalty").order_by("-date_joined")[:20]
    coupons = Coupon.objects.all().order_by("-created_at")
    flash_sales = FlashSale.objects.prefetch_related("products").order_by("-created_at")
    active_flash_sale = flash_sales.filter(is_active=True).first()
    flash_sale_product_ids = set(active_flash_sale.products.values_list("id", flat=True)) if active_flash_sale else set()
    banners = PromotionalBanner.objects.all()[:10]
    ai_settings = AISettings.get_active()
    support_cfg = SupportConfiguration.get_active()
    reward_rule = RewardRule.objects.filter(is_active=True).first() or RewardRule.objects.create()
    faqs = FAQ.objects.all()
    inquiries = ContactMessage.objects.all()[:15]

    return render(request, "dashboard/admin_dashboard.html", {
        "total_revenue": total_revenue,
        "total_orders": Order.objects.count(),
        "pending_orders": Order.objects.filter(status__in=[Order.STATUS_PENDING, Order.STATUS_CONFIRMED, Order.STATUS_PROCESSING]).count(),
        "completed_orders": Order.objects.filter(status=Order.STATUS_DELIVERED).count(),
        "total_customers": User.objects.filter(is_staff=False).count(),
        "total_products": Product.objects.filter(is_active=True).count(),
        "low_stock_count": low_stock_items.count(),
        "low_stock_items": low_stock_items,
        "orders": orders,
        "products": products,
        "categories": Category.objects.all().order_by("display_order", "name"),
        "brands": Brand.objects.all().order_by("name"),
        "customers": customers,
        "coupons": coupons,
        "flash_sales": flash_sales,
        "active_flash_sale": active_flash_sale,
        "flash_sale_product_ids": flash_sale_product_ids,
        "banners": banners,
        "ai_settings": ai_settings,
        "support_cfg": support_cfg,
        "reward_rule": reward_rule,
        "faqs": faqs,
        "inquiries": inquiries,
        "ai_rec_count": ProductRecommendation.objects.count(),
        "order_statuses": [c[0] for c in Order.STATUS_CHOICES],
    })
