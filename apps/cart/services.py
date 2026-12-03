from apps.cart.models import Cart
from apps.products.models import ProductVariant


def get_or_create_cart(request):
    """Return persistent cart for authenticated user or session, merging guest items on login."""
    if not request.session.session_key:
        request.session.create()
    session_key = request.session.session_key

    if request.user.is_authenticated:
        user_cart, _ = Cart.objects.get_or_create(user=request.user)
        guest_cart = Cart.objects.filter(session_key=session_key, user__isnull=True).first()
        if guest_cart and guest_cart.pk != user_cart.pk:
            for item in guest_cart.items.select_related("product", "variant"):
                existing = user_cart.items.filter(product=item.product, variant=item.variant).first()
                max_stock = item.available_stock
                if existing:
                    existing.quantity = min(existing.quantity + item.quantity, max(max_stock, 1))
                    existing.save()
                else:
                    item.cart = user_cart
                    item.quantity = min(item.quantity, max(max_stock, 1))
                    item.save()
            if guest_cart.coupon_code and not user_cart.coupon_code:
                user_cart.coupon_code = guest_cart.coupon_code
                user_cart.save(update_fields=["coupon_code"])
            guest_cart.delete()
        return user_cart

    cart, _ = Cart.objects.get_or_create(session_key=session_key, user__isnull=True)
    return cart


def calculate_cart_totals(cart, delivery_method="standard", user=None):
    """Authoritative backend calculation of subtotal, discounts, loyalty, shipping, tax, and final payable."""
    from decimal import Decimal
    from apps.dashboard.models import Coupon
    from apps.loyalty.models import LoyaltyAccount, RewardRule

    subtotal = cart.subtotal
    coupon_discount = Decimal("0.00")
    coupon_message = ""
    applied_coupon = None

    if cart.coupon_code:
        coupon = Coupon.objects.filter(code__iexact=cart.coupon_code.strip()).first()
        if coupon:
            ok, msg = coupon.is_valid_for_amount(subtotal)
            if ok:
                coupon_discount = coupon.compute_discount(subtotal)
                applied_coupon = coupon
                coupon_message = msg
            else:
                coupon_message = msg
        else:
            coupon_message = "Invalid coupon code."

    tier_discount = Decimal("0.00")
    loyalty_discount = Decimal("0.00")
    points_used = 0

    if user and user.is_authenticated:
        loyalty, _ = LoyaltyAccount.objects.get_or_create(user=user)
        if loyalty.tier_discount_percent > 0 and subtotal > Decimal("0.00"):
            tier_discount = (subtotal * Decimal(loyalty.tier_discount_percent) / Decimal("100")).quantize(
                Decimal("0.01")
            )
        if cart.loyalty_points_to_redeem > 0 and subtotal > Decimal("0.00"):
            rule = RewardRule.objects.filter(is_active=True).first() or RewardRule.objects.create()
            if loyalty.points_balance >= rule.min_redeem_points:
                usable_pts = min(cart.loyalty_points_to_redeem, loyalty.points_balance)
                max_allowed_discount = (subtotal * Decimal(rule.max_redeem_percent) / Decimal("100")).quantize(
                    Decimal("0.01")
                )
                raw_discount = Decimal(usable_pts) * rule.point_value_inr
                loyalty_discount = min(raw_discount, max_allowed_discount, max(Decimal("0.00"), subtotal - coupon_discount - tier_discount))
                if rule.point_value_inr > 0:
                    points_used = int(loyalty_discount / rule.point_value_inr)

    taxable_amount = max(Decimal("0.00"), subtotal - coupon_discount - tier_discount - loyalty_discount)
    if subtotal == Decimal("0.00"):
        shipping_amount = Decimal("0.00")
    elif delivery_method == "express":
        shipping_amount = Decimal("149.00")
    else:
        shipping_amount = Decimal("0.00") if taxable_amount >= Decimal("999.00") else Decimal("79.00")

    tax_amount = (taxable_amount * Decimal("0.18")).quantize(Decimal("0.01"))
    total_amount = (taxable_amount + shipping_amount + tax_amount).quantize(Decimal("0.01"))

    return {
        "subtotal": subtotal,
        "original_subtotal": cart.original_subtotal,
        "product_savings": cart.product_savings,
        "coupon_discount": coupon_discount,
        "tier_discount": tier_discount,
        "loyalty_discount": loyalty_discount,
        "loyalty_points_used": points_used,
        "shipping_amount": shipping_amount,
        "tax_amount": tax_amount,
        "total_amount": total_amount,
        "coupon_code": applied_coupon.code if applied_coupon else "",
        "coupon_message": coupon_message,
        "item_count": cart.item_count,
    }
