from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, render
from apps.accounts.models import Address
from apps.cart.services import calculate_cart_totals, get_or_create_cart
from apps.dashboard.models import Coupon
from apps.loyalty.services import ensure_loyalty_account
from apps.recommendations.engine import get_frequently_bought_together
from apps.wishlist.models import Wishlist
from apps.wishlist.services import get_or_create_wishlist


@login_required
def cart_view(request):
    cart = get_or_create_cart(request)
    totals = calculate_cart_totals(cart, user=request.user)
    suggestions = get_frequently_bought_together(limit=4)
    active_coupons = Coupon.objects.filter(is_active=True)[:3]
    loyalty = ensure_loyalty_account(request.user) if request.user.is_authenticated else None
    return render(request, "cart/cart.html", {
        "cart": cart,
        "items": cart.items.select_related("product", "variant").prefetch_related("product__images"),
        "totals": totals,
        "suggestions": suggestions,
        "active_coupons": active_coupons,
        "loyalty": loyalty,
    })


@login_required
def checkout_view(request):
    cart = get_or_create_cart(request)
    totals = calculate_cart_totals(cart, user=request.user)
    addresses = Address.objects.filter(user=request.user) if request.user.is_authenticated else []
    loyalty = ensure_loyalty_account(request.user) if request.user.is_authenticated else None
    return render(request, "orders/checkout.html", {
        "cart": cart,
        "items": cart.items.select_related("product", "variant").prefetch_related("product__images"),
        "totals": totals,
        "addresses": addresses,
        "loyalty": loyalty,
        "razorpay_configured": bool(settings.RAZORPAY_KEY_ID and settings.RAZORPAY_KEY_SECRET),
        "stripe_configured": bool(settings.STRIPE_PUBLIC_KEY and settings.STRIPE_SECRET_KEY),
    })


@login_required
def wishlist_view(request):
    wl = get_or_create_wishlist(request)
    items = wl.items.select_related("product", "product__category", "product__brand").prefetch_related("product__images", "product__variants")
    return render(request, "wishlist/wishlist.html", {"wishlist": wl, "items": items})


def shared_wishlist_view(request, token):
    wl = get_object_or_404(Wishlist, share_token=token)
    items = wl.items.select_related("product", "product__category", "product__brand").prefetch_related("product__images")
    return render(request, "wishlist/wishlist.html", {"wishlist": wl, "items": items, "is_shared": True})
