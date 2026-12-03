from datetime import timedelta
from decimal import Decimal
from django.db.models import Count, Sum
from django.db.models.functions import TruncDate, TruncMonth
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import permissions, status
from rest_framework.decorators import api_view, parser_classes, permission_classes
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response

from apps.accounts.models import User
from apps.dashboard.models import AISettings, Coupon, FlashSale, PromotionalBanner
from apps.loyalty.models import RewardRule
from apps.orders.models import Order
from apps.orders.services import update_order_status
from apps.products.models import Brand, Category, Inventory, Product, ProductImage
from apps.support.models import SupportConfiguration


def _as_bool(val, default=False):
    if val is None:
        return default
    if isinstance(val, bool):
        return val
    return str(val).strip().lower() in ("1", "true", "yes", "on")


@api_view(["GET"])
@permission_classes([permissions.IsAdminUser])
def api_admin_analytics(request):
    total_revenue = Order.objects.exclude(status=Order.STATUS_CANCELLED).aggregate(s=Sum("total_amount"))["s"] or Decimal("0.00")
    total_orders = Order.objects.count()
    pending_orders = Order.objects.filter(status__in=[Order.STATUS_PENDING, Order.STATUS_CONFIRMED, Order.STATUS_PROCESSING]).count()
    completed_orders = Order.objects.filter(status=Order.STATUS_DELIVERED).count()
    total_customers = User.objects.filter(is_staff=False).count()
    total_products = Product.objects.filter(is_active=True).count()
    low_stock_count = Inventory.objects.filter(quantity_available__lte=5).count()

    monthly_qs = (
        Order.objects.exclude(status=Order.STATUS_CANCELLED)
        .annotate(month=TruncMonth("created_at"))
        .values("month")
        .annotate(revenue=Sum("total_amount"), orders=Count("id"))
        .order_by("month")
    )
    monthly_labels = [m["month"].strftime("%b %Y") for m in monthly_qs if m["month"]]
    monthly_revenue = [float(m["revenue"] or 0) for m in monthly_qs if m["month"]]

    week_ago = timezone.now() - timedelta(days=6)
    daily_qs = (
        Order.objects.filter(created_at__gte=week_ago)
        .exclude(status=Order.STATUS_CANCELLED)
        .annotate(day=TruncDate("created_at"))
        .values("day")
        .annotate(revenue=Sum("total_amount"), orders=Count("id"))
        .order_by("day")
    )
    weekly_labels = [d["day"].strftime("%d %b") for d in daily_qs if d["day"]]
    weekly_sales = [float(d["revenue"] or 0) for d in daily_qs if d["day"]]

    top_products = list(
        Product.objects.filter(is_active=True)
        .order_by("-purchase_count", "-average_rating")[:6]
        .values("id", "title", "sku", "discounted_price", "purchase_count", "average_rating")
    )

    return Response({
        "kpis": {
            "total_revenue": str(total_revenue),
            "total_orders": total_orders,
            "pending_orders": pending_orders,
            "completed_orders": completed_orders,
            "total_customers": total_customers,
            "total_products": total_products,
            "low_stock_count": low_stock_count,
        },
        "charts": {
            "monthly_labels": monthly_labels or ["Current"],
            "monthly_revenue": monthly_revenue or [float(total_revenue)],
            "weekly_labels": weekly_labels or ["Today"],
            "weekly_sales": weekly_sales or [float(total_revenue)],
        },
        "top_products": top_products,
    })


@api_view(["POST"])
@permission_classes([permissions.IsAdminUser])
def api_admin_update_order_status(request, order_id):
    order = get_object_or_404(Order, pk=order_id)
    new_status = request.data.get("status")
    valid = {c[0] for c in Order.STATUS_CHOICES}
    if new_status not in valid:
        return Response({"detail": "Invalid order status."}, status=status.HTTP_400_BAD_REQUEST)
    update_order_status(order, new_status, request.data.get("note") or f"Updated by admin ({request.user.username})")
    if request.data.get("payment_status") in {"Pending", "Paid", "Failed", "Refunded"}:
        order.payment_status = request.data["payment_status"]
        order.save(update_fields=["payment_status"])
    return Response({"order_number": order.order_number, "status": order.status, "payment_status": order.payment_status})


@api_view(["POST"])
@permission_classes([permissions.IsAdminUser])
@parser_classes([MultiPartParser, FormParser, JSONParser])
def api_admin_save_product(request):
    data = request.data
    pid = data.get("id")
    cat = get_object_or_404(Category, pk=data.get("category_id"))
    brand = get_object_or_404(Brand, pk=data.get("brand_id"))
    if pid:
        product = get_object_or_404(Product, pk=pid)
    else:
        product = Product(sku=(data.get("sku") or "").strip() or f"VSK-{Product.objects.count()+1001}")

    product.title = data["title"].strip()
    product.category = cat
    product.brand = brand
    product.short_description = (data.get("short_description") or data.get("description") or product.title)[:280].strip()
    product.description = (data.get("description") or product.short_description or product.title).strip()
    product.original_price = Decimal(str(data.get("original_price") or data["discounted_price"]))
    product.discounted_price = Decimal(str(data["discounted_price"]))
    product.is_featured = _as_bool(data.get("is_featured"), False)
    product.is_trending = _as_bool(data.get("is_trending"), False)
    product.is_best_seller = _as_bool(data.get("is_best_seller"), False)
    product.is_new_arrival = _as_bool(data.get("is_new_arrival"), True)
    product.is_active = _as_bool(data.get("is_active"), True)
    product.save()

    uploaded_img = request.FILES.get("image")
    if uploaded_img:
        ProductImage.objects.create(
            product=product,
            image=uploaded_img,
            alt_text=product.title,
            is_primary=not product.images.filter(is_primary=True).exists(),
        )

    stock = int(data.get("stock", 25))
    inv, _ = Inventory.objects.get_or_create(product=product)
    inv.quantity_available = stock
    inv.save(update_fields=["quantity_available", "updated_at"])
    return Response(
        {"id": product.id, "slug": product.slug, "title": product.title},
        status=status.HTTP_201_CREATED if not pid else status.HTTP_200_OK,
    )


@api_view(["POST", "PATCH"])
@permission_classes([permissions.IsAdminUser])
def api_admin_toggle_product_flags(request, pk):
    """Toggle Trending, Latest (New Arrival), Best Seller, Featured, or update stock/price inline."""
    product = get_object_or_404(Product, pk=pk)
    data = request.data
    updated_fields = []
    for flag in ("is_trending", "is_new_arrival", "is_best_seller", "is_featured", "is_active"):
        if flag in data:
            setattr(product, flag, _as_bool(data[flag]))
            updated_fields.append(flag)
    if "discounted_price" in data and data["discounted_price"]:
        product.discounted_price = Decimal(str(data["discounted_price"]))
        if product.original_price < product.discounted_price:
            product.original_price = product.discounted_price
            updated_fields.append("original_price")
        updated_fields.append("discounted_price")
    if updated_fields:
        product.save(update_fields=updated_fields)

    if "stock" in data and data["stock"] is not None:
        inv, _ = Inventory.objects.get_or_create(product=product)
        inv.quantity_available = max(0, int(data["stock"]))
        inv.save(update_fields=["quantity_available", "updated_at"])

    return Response({
        "id": product.id,
        "is_trending": product.is_trending,
        "is_new_arrival": product.is_new_arrival,
        "is_best_seller": product.is_best_seller,
        "is_featured": product.is_featured,
        "stock": product.total_stock,
        "discounted_price": str(product.discounted_price),
    })


@api_view(["DELETE"])
@permission_classes([permissions.IsAdminUser])
def api_admin_delete_product(request, pk):
    product = get_object_or_404(Product, pk=pk)
    product.is_active = False
    product.save(update_fields=["is_active"])
    return Response({"deleted": True})


@api_view(["POST"])
@permission_classes([permissions.IsAdminUser])
@parser_classes([MultiPartParser, FormParser, JSONParser])
def api_admin_create_category(request):
    name = (request.data.get("name") or "").strip()
    if not name:
        return Response({"detail": "Category name is required."}, status=status.HTTP_400_BAD_REQUEST)
    cat, created = Category.objects.get_or_create(
        name=name,
        defaults={
            "description": (request.data.get("description") or "").strip(),
            "icon_name": (request.data.get("icon_name") or "sparkles").strip(),
            "is_featured": _as_bool(request.data.get("is_featured"), True),
            "display_order": Category.objects.count() + 1,
        },
    )
    if request.FILES.get("image"):
        cat.image = request.FILES["image"]
        cat.save(update_fields=["image"])
    return Response(
        {"id": cat.id, "name": cat.name, "slug": cat.slug},
        status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
    )


@api_view(["POST"])
@permission_classes([permissions.IsAdminUser])
def api_admin_create_brand(request):
    name = (request.data.get("name") or "").strip()
    if not name:
        return Response({"detail": "Brand name is required."}, status=status.HTTP_400_BAD_REQUEST)
    brand, created = Brand.objects.get_or_create(
        name=name,
        defaults={"description": (request.data.get("description") or "").strip()},
    )
    return Response(
        {"id": brand.id, "name": brand.name, "slug": brand.slug},
        status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
    )


@api_view(["POST"])
@permission_classes([permissions.IsAdminUser])
def api_admin_save_flash_sale(request):
    data = request.data
    title = (data.get("title") or "").strip()
    if not title:
        return Response({"detail": "Flash sale title is required."}, status=status.HTTP_400_BAD_REQUEST)
    hours = max(1, int(data.get("duration_hours", 48)))
    ends_at = timezone.now() + timedelta(hours=hours)
    sale_id = data.get("id")
    if sale_id:
        sale = get_object_or_404(FlashSale, pk=sale_id)
        sale.title = title
        sale.subtitle = (data.get("subtitle") or "").strip()
        sale.discount_badge = (data.get("discount_badge") or "FLASH SALE").strip()
        sale.ends_at = ends_at
        sale.is_active = _as_bool(data.get("is_active"), True)
        sale.save()
    else:
        sale = FlashSale.objects.create(
            title=title,
            subtitle=(data.get("subtitle") or "Limited-time curated deals live now.").strip(),
            discount_badge=(data.get("discount_badge") or "UP TO 40% OFF").strip(),
            ends_at=ends_at,
            is_active=_as_bool(data.get("is_active"), True),
        )
    product_ids = data.get("product_ids") or []
    if product_ids:
        sale.products.set(Product.objects.filter(id__in=product_ids))
    return Response({"id": sale.id, "title": sale.title, "product_count": sale.products.count()}, status=status.HTTP_201_CREATED)


@api_view(["POST"])
@permission_classes([permissions.IsAdminUser])
def api_admin_save_banner(request):
    data = request.data
    title = (data.get("title") or "").strip()
    if not title:
        return Response({"detail": "Banner title is required."}, status=status.HTTP_400_BAD_REQUEST)
    banner = PromotionalBanner.objects.create(
        title=title,
        subtitle=(data.get("subtitle") or "").strip(),
        badge_text=(data.get("badge_text") or "New Launch").strip(),
        cta_text=(data.get("cta_text") or "Shop Now").strip(),
        cta_url=(data.get("cta_url") or "/products/").strip(),
        is_active=True,
    )
    return Response({"id": banner.id, "title": banner.title}, status=status.HTTP_201_CREATED)


@api_view(["POST"])
@permission_classes([permissions.IsAdminUser])
def api_admin_create_coupon(request):
    data = request.data
    coupon = Coupon.objects.create(
        code=data["code"].strip().upper(),
        description=(data.get("description") or "").strip(),
        discount_type=data.get("discount_type", Coupon.TYPE_PERCENT),
        discount_value=Decimal(str(data["discount_value"])),
        min_order_amount=Decimal(str(data.get("min_order_amount") or 0)),
        usage_limit=int(data.get("usage_limit") or 500),
        is_active=True,
    )
    return Response({"id": coupon.id, "code": coupon.code}, status=status.HTTP_201_CREATED)


@api_view(["POST"])
@permission_classes([permissions.IsAdminUser])
def api_admin_update_settings(request):
    data = request.data
    if "whatsapp_number" in data or "support_email" in data:
        cfg = SupportConfiguration.get_active()
        for f in ("whatsapp_number", "whatsapp_greeting", "support_email", "support_phone", "support_hours", "return_policy_summary", "shipping_policy_summary"):
            if f in data:
                setattr(cfg, f, data[f])
        cfg.save()

    if "enable_recommendations" in data or "enable_ai_assistant" in data or "ai_model_name" in data:
        ai = AISettings.get_active()
        for f in ("enable_recommendations", "enable_collaborative_filtering", "enable_ai_assistant", "ai_provider", "ai_model_name", "assistant_persona"):
            if f in data:
                setattr(ai, f, data[f])
        ai.save()

    if "points_per_100_inr" in data or "signup_bonus_points" in data:
        rule = RewardRule.objects.filter(is_active=True).first() or RewardRule.objects.create()
        for f in ("points_per_100_inr", "min_redeem_points", "max_redeem_percent", "signup_bonus_points", "referral_referrer_points"):
            if f in data:
                setattr(rule, f, int(data[f]))
        rule.save()

    return Response({"saved": True, "message": "Store configurations updated."})
