from django.shortcuts import get_object_or_404
from rest_framework import permissions, status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from apps.cart.models import CartItem
from apps.cart.services import calculate_cart_totals, get_or_create_cart
from apps.dashboard.models import Coupon
from apps.loyalty.models import LoyaltyAccount
from apps.products.models import Product, ProductVariant
from apps.recommendations.models import UserProductInteraction


def serialize_cart(cart, request):
    delivery_method = request.query_params.get("delivery_method") or request.data.get("delivery_method") or "standard"
    totals = calculate_cart_totals(cart, delivery_method=delivery_method, user=request.user)
    items = []
    for item in cart.items.select_related("product", "variant").prefetch_related("product__images"):
        items.append({
            "id": item.id,
            "product_id": item.product_id,
            "slug": item.product.slug,
            "title": item.product.title,
            "brand": item.product.brand.name,
            "variant_id": item.variant_id,
            "variant_name": item.variant.name if item.variant else "",
            "quantity": item.quantity,
            "available_stock": item.available_stock,
            "unit_price": str(item.unit_price),
            "original_price": str(item.product.original_price),
            "line_total": str(item.line_total),
            "image_url": item.product.primary_image_url,
            "url": f"/products/{item.product.slug}/",
        })
    return {
        "items": items,
        "subtotal": str(totals["subtotal"]),
        "original_subtotal": str(totals["original_subtotal"]),
        "product_savings": str(totals["product_savings"]),
        "coupon_discount": str(totals["coupon_discount"]),
        "tier_discount": str(totals["tier_discount"]),
        "loyalty_discount": str(totals["loyalty_discount"]),
        "loyalty_points_used": totals["loyalty_points_used"],
        "shipping_amount": str(totals["shipping_amount"]),
        "tax_amount": str(totals["tax_amount"]),
        "total_amount": str(totals["total_amount"]),
        "coupon_code": totals["coupon_code"],
        "coupon_message": totals["coupon_message"],
        "item_count": totals["item_count"],
    }


@api_view(["GET"])
@permission_classes([permissions.IsAuthenticated])
def api_cart_detail(request):
    cart = get_or_create_cart(request)
    return Response(serialize_cart(cart, request))


@api_view(["POST"])
@permission_classes([permissions.IsAuthenticated])
def api_cart_add(request):
    cart = get_or_create_cart(request)
    product = get_object_or_404(Product, pk=request.data.get("product_id"), is_active=True)
    variant_id = request.data.get("variant_id")
    variant = None
    if variant_id:
        variant = get_object_or_404(ProductVariant, pk=variant_id, product=product, is_active=True)
    elif product.variants.filter(is_active=True).exists():
        variant = product.variants.filter(is_active=True, stock__gt=0).first() or product.variants.filter(is_active=True).first()

    try:
        qty = int(request.data.get("quantity", 1))
    except (TypeError, ValueError):
        qty = 1
    if qty < 1:
        return Response({"detail": "Quantity must be at least 1."}, status=status.HTTP_400_BAD_REQUEST)

    max_stock = variant.stock if variant else product.total_stock
    if max_stock <= 0:
        return Response({"detail": "This product is currently out of stock."}, status=status.HTTP_400_BAD_REQUEST)

    item = CartItem.objects.filter(cart=cart, product=product, variant=variant).first()
    new_qty = (item.quantity + qty) if item else qty
    if new_qty > max_stock:
        return Response(
            {"detail": f"Only {max_stock} unit(s) available in stock."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    if item:
        item.quantity = new_qty
        item.save(update_fields=["quantity", "updated_at"])
    else:
        CartItem.objects.create(cart=cart, product=product, variant=variant, quantity=qty)

    UserProductInteraction.objects.create(
        user=request.user if request.user.is_authenticated else None,
        session_key=request.session.session_key or "",
        product=product,
        action=UserProductInteraction.ACTION_CART,
        weight=3.0,
    )
    return Response(serialize_cart(cart, request), status=status.HTTP_201_CREATED)


@api_view(["PATCH"])
@permission_classes([permissions.IsAuthenticated])
def api_cart_update(request):
    cart = get_or_create_cart(request)
    item = get_object_or_404(CartItem, pk=request.data.get("item_id"), cart=cart)
    try:
        qty = int(request.data.get("quantity", 1))
    except (TypeError, ValueError):
        return Response({"detail": "Invalid quantity."}, status=status.HTTP_400_BAD_REQUEST)

    if qty <= 0:
        item.delete()
    else:
        max_stock = item.available_stock
        if qty > max_stock:
            return Response({"detail": f"Only {max_stock} unit(s) available."}, status=status.HTTP_400_BAD_REQUEST)
        item.quantity = qty
        item.save(update_fields=["quantity", "updated_at"])
    return Response(serialize_cart(cart, request))


@api_view(["DELETE", "POST"])
@permission_classes([permissions.IsAuthenticated])
def api_cart_remove(request):
    cart = get_or_create_cart(request)
    item_id = request.data.get("item_id") or request.query_params.get("item_id")
    item = get_object_or_404(CartItem, pk=item_id, cart=cart)
    item.delete()
    return Response(serialize_cart(cart, request))


@api_view(["POST"])
@permission_classes([permissions.IsAuthenticated])
def api_cart_apply_coupon(request):
    cart = get_or_create_cart(request)
    code = (request.data.get("code") or "").strip().upper()
    if not code:
        cart.coupon_code = ""
        cart.save(update_fields=["coupon_code"])
        return Response(serialize_cart(cart, request))

    coupon = Coupon.objects.filter(code__iexact=code).first()
    if not coupon:
        return Response({"detail": "Invalid coupon code."}, status=status.HTTP_400_BAD_REQUEST)
    ok, msg = coupon.is_valid_for_amount(cart.subtotal)
    if not ok:
        return Response({"detail": msg}, status=status.HTTP_400_BAD_REQUEST)

    cart.coupon_code = coupon.code
    cart.save(update_fields=["coupon_code"])
    return Response(serialize_cart(cart, request))


@api_view(["POST"])
@permission_classes([permissions.IsAuthenticated])
def api_cart_redeem_points(request):
    cart = get_or_create_cart(request)
    try:
        points = int(request.data.get("points", 0))
    except (TypeError, ValueError):
        return Response({"detail": "Invalid points value."}, status=status.HTTP_400_BAD_REQUEST)
    loyalty, _ = LoyaltyAccount.objects.get_or_create(user=request.user)
    if points < 0 or points > loyalty.points_balance:
        return Response({"detail": "Requested points exceed your available balance."}, status=status.HTTP_400_BAD_REQUEST)
    cart.loyalty_points_to_redeem = points
    cart.save(update_fields=["loyalty_points_to_redeem"])
    return Response(serialize_cart(cart, request))
