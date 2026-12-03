from django.shortcuts import get_object_or_404
from rest_framework import permissions, status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from apps.cart.services import get_or_create_cart
from apps.cart.models import CartItem
from apps.products.models import Product
from apps.products.serializers import ProductListSerializer
from apps.recommendations.models import UserProductInteraction
from apps.wishlist.models import WishlistItem
from apps.wishlist.services import get_or_create_wishlist


@api_view(["GET"])
@permission_classes([permissions.IsAuthenticated])
def api_wishlist_detail(request):
    wl = get_or_create_wishlist(request)
    products = [item.product for item in wl.items.select_related("product", "product__category", "product__brand").prefetch_related("product__images", "product__variants")]
    return Response({
        "items": ProductListSerializer(products, many=True).data,
        "count": wl.item_count,
        "share_token": str(wl.share_token),
    })


@api_view(["POST"])
@permission_classes([permissions.IsAuthenticated])
def api_wishlist_add(request):
    wl = get_or_create_wishlist(request)
    product = get_object_or_404(Product, pk=request.data.get("product_id"), is_active=True)
    _, created = WishlistItem.objects.get_or_create(wishlist=wl, product=product)
    if created:
        UserProductInteraction.objects.create(
            user=request.user if request.user.is_authenticated else None,
            session_key=request.session.session_key or "",
            product=product,
            action=UserProductInteraction.ACTION_WISHLIST,
            weight=2.0,
        )
    return Response({"added": True, "count": wl.item_count}, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)


@api_view(["DELETE", "POST"])
@permission_classes([permissions.IsAuthenticated])
def api_wishlist_remove(request):
    wl = get_or_create_wishlist(request)
    product_id = request.data.get("product_id") or request.query_params.get("product_id")
    WishlistItem.objects.filter(wishlist=wl, product_id=product_id).delete()
    return Response({"removed": True, "count": wl.item_count})


@api_view(["POST"])
@permission_classes([permissions.IsAuthenticated])
def api_wishlist_move_to_cart(request):
    wl = get_or_create_wishlist(request)
    product = get_object_or_404(Product, pk=request.data.get("product_id"), is_active=True)
    cart = get_or_create_cart(request)
    variant = product.variants.filter(is_active=True, stock__gt=0).first()
    max_stock = variant.stock if variant else product.total_stock
    if max_stock <= 0:
        return Response({"detail": "Product is out of stock."}, status=status.HTTP_400_BAD_REQUEST)
    item, created = CartItem.objects.get_or_create(cart=cart, product=product, variant=variant, defaults={"quantity": 1})
    if not created and item.quantity < max_stock:
        item.quantity += 1
        item.save(update_fields=["quantity"])
    WishlistItem.objects.filter(wishlist=wl, product=product).delete()
    return Response({"wishlist_count": wl.item_count, "cart_count": cart.item_count})
