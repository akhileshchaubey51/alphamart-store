from decimal import Decimal
from django.shortcuts import get_object_or_404
from rest_framework import permissions, status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from apps.notifications.models import BackInStockSubscription, Notification, PriceDropAlert
from apps.products.models import Product


@api_view(["GET"])
@permission_classes([permissions.IsAuthenticated])
def api_notifications_list(request):
    items = [
        {
            "id": n.id,
            "category": n.category,
            "title": n.title,
            "message": n.message,
            "link": n.link,
            "is_read": n.is_read,
            "created_at": n.created_at.strftime("%d %b, %I:%M %p"),
        }
        for n in Notification.objects.filter(user=request.user)[:30]
    ]
    unread = Notification.objects.filter(user=request.user, is_read=False).count()
    return Response({"notifications": items, "unread_count": unread})


@api_view(["PATCH", "POST"])
@permission_classes([permissions.IsAuthenticated])
def api_notification_read(request, pk):
    notif = get_object_or_404(Notification, pk=pk, user=request.user)
    notif.is_read = True
    notif.save(update_fields=["is_read"])
    return Response({"id": notif.id, "is_read": True})


@api_view(["POST"])
@permission_classes([permissions.AllowAny])
def api_back_in_stock(request):
    product = get_object_or_404(Product, pk=request.data.get("product_id"))
    email = (request.data.get("email") or (request.user.email if request.user.is_authenticated else "")).strip().lower()
    if not email or "@" not in email:
        return Response({"detail": "Valid email required."}, status=status.HTTP_400_BAD_REQUEST)
    BackInStockSubscription.objects.get_or_create(
        product=product, email=email, defaults={"user": request.user if request.user.is_authenticated else None}
    )
    return Response({"message": "We will notify you when this item is back in stock."}, status=status.HTTP_201_CREATED)


@api_view(["POST"])
@permission_classes([permissions.AllowAny])
def api_price_drop_alert(request):
    product = get_object_or_404(Product, pk=request.data.get("product_id"))
    email = (request.data.get("email") or (request.user.email if request.user.is_authenticated else "")).strip().lower()
    if not email or "@" not in email:
        return Response({"detail": "Valid email required."}, status=status.HTTP_400_BAD_REQUEST)
    target = Decimal(str(request.data.get("target_price") or (product.discounted_price * Decimal("0.9"))))
    PriceDropAlert.objects.create(
        product=product,
        user=request.user if request.user.is_authenticated else None,
        email=email,
        target_price=target,
    )
    return Response({"message": f"Price-drop alert set for ₹{target:.0f}."}, status=status.HTTP_201_CREATED)
