from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from rest_framework import permissions, status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from apps.cart.services import get_or_create_cart
from apps.orders.models import Order, ReturnRequest
from apps.orders.services import create_order_from_cart, update_order_status
from apps.products.models import Inventory, ProductVariant


def serialize_order(order: Order) -> dict:
    shipment = getattr(order, "shipment", None)
    return {
        "id": order.id,
        "order_number": order.order_number,
        "customer_name": order.customer_name,
        "customer_email": order.customer_email,
        "customer_phone": order.customer_phone,
        "shipping_address": order.shipping_address,
        "delivery_method": order.delivery_method,
        "payment_method": order.payment_method,
        "payment_status": order.payment_status,
        "status": order.status,
        "can_cancel": order.can_cancel,
        "can_return": order.can_return,
        "subtotal": str(order.subtotal),
        "discount_amount": str(order.discount_amount),
        "loyalty_discount": str(order.loyalty_discount),
        "loyalty_points_used": order.loyalty_points_used,
        "loyalty_points_earned": order.loyalty_points_earned,
        "shipping_amount": str(order.shipping_amount),
        "tax_amount": str(order.tax_amount),
        "total_amount": str(order.total_amount),
        "coupon_code": order.coupon_code,
        "status_history": order.status_history,
        "tracking_number": shipment.tracking_number if shipment else "",
        "estimated_delivery": shipment.estimated_delivery.isoformat() if (shipment and shipment.estimated_delivery) else "",
        "created_at": order.created_at.isoformat(),
        "items": [
            {
                "id": it.id,
                "product_id": it.product_id,
                "title": it.product_title,
                "variant_name": it.variant_name,
                "sku": it.sku,
                "unit_price": str(it.unit_price),
                "quantity": it.quantity,
                "line_total": str(it.line_total),
                "image_url": it.image_url,
            }
            for it in order.items.all()
        ],
    }


@api_view(["POST"])
@permission_classes([permissions.IsAuthenticated])
def api_order_create(request):
    data = request.data
    idempotency_key = (data.get("idempotency_key") or "").strip() or None
    if idempotency_key:
        existing = Order.objects.filter(idempotency_key=idempotency_key).first()
        if existing:
            return Response({"order": serialize_order(existing)}, status=status.HTTP_200_OK)

    cart = get_or_create_cart(request)
    if cart.item_count == 0:
        return Response({"detail": "Your cart is empty."}, status=status.HTTP_400_BAD_REQUEST)

    customer_name = (data.get("customer_name") or "").strip()
    customer_email = (data.get("customer_email") or "").strip()
    customer_phone = (data.get("customer_phone") or "").strip()
    address = data.get("shipping_address") or {}
    delivery_method = data.get("delivery_method") or Order.DELIVERY_STANDARD
    payment_method = data.get("payment_method") or Order.PAYMENT_RAZORPAY

    if not customer_name or not customer_email or not customer_phone:
        return Response({"detail": "Customer name, email, and phone are required."}, status=status.HTTP_400_BAD_REQUEST)
    for req_field in ("line1", "city", "state", "postal_code"):
        if not (address.get(req_field) or "").strip():
            return Response({"detail": f"Shipping {req_field} is required."}, status=status.HTTP_400_BAD_REQUEST)

    try:
        order = create_order_from_cart(
            cart=cart,
            user=request.user if request.user.is_authenticated else None,
            customer_name=customer_name,
            customer_email=customer_email,
            customer_phone=customer_phone,
            shipping_address=address,
            delivery_method=delivery_method,
            payment_method=payment_method,
            idempotency_key=idempotency_key,
            notes=(data.get("notes") or "").strip(),
        )
    except ValueError as exc:
        return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

    # Track recent guest order in session so guest confirmation/tracking works securely
    recent_orders = request.session.get("guest_orders", [])
    if order.order_number not in recent_orders:
        recent_orders.append(order.order_number)
        request.session["guest_orders"] = recent_orders[-10:]

    return Response({"order": serialize_order(order)}, status=status.HTTP_201_CREATED)


@api_view(["GET"])
@permission_classes([permissions.IsAuthenticated])
def api_order_list(request):
    orders = Order.objects.filter(user=request.user).prefetch_related("items").select_related("shipment")
    return Response({"orders": [serialize_order(o) for o in orders]})


def _resolve_authorized_order(request, pk_or_number):
    if str(pk_or_number).isdigit():
        order = get_object_or_404(Order, pk=int(pk_or_number))
    else:
        order = get_object_or_404(Order, order_number=pk_or_number)

    if request.user.is_authenticated and (order.user_id == request.user.id or request.user.is_staff):
        return order
    if order.order_number in request.session.get("guest_orders", []):
        return order
    return None


@api_view(["GET"])
@permission_classes([permissions.AllowAny])
def api_order_detail(request, pk_or_number):
    order = _resolve_authorized_order(request, pk_or_number)
    if not order:
        return Response({"detail": "Order not found or permission denied."}, status=status.HTTP_404_NOT_FOUND)
    return Response({"order": serialize_order(order)})


@api_view(["POST"])
@permission_classes([permissions.IsAuthenticated])
@transaction.atomic
def api_order_cancel(request, pk_or_number):
    order = _resolve_authorized_order(request, pk_or_number)
    if not order:
        return Response({"detail": "Order not found."}, status=status.HTTP_404_NOT_FOUND)
    if not order.can_cancel:
        return Response({"detail": f"Order in '{order.status}' state cannot be cancelled."}, status=status.HTTP_400_BAD_REQUEST)

    # Restock items safely
    for item in order.items.select_related("product", "variant"):
        if item.variant_id:
            v = ProductVariant.objects.select_for_update().get(pk=item.variant_id)
            v.stock += item.quantity
            v.save(update_fields=["stock"])
            inv = Inventory.objects.select_for_update().filter(product=item.product).first()
            if inv:
                inv.sync_from_variants()
        elif item.product_id:
            inv = Inventory.objects.select_for_update().filter(product=item.product).first()
            if inv:
                inv.quantity_available += item.quantity
                inv.save(update_fields=["quantity_available"])

    update_order_status(order, Order.STATUS_CANCELLED, request.data.get("reason") or "Cancelled by customer.")
    if order.payment_status == "Paid":
        order.payment_status = "Refunded"
        order.save(update_fields=["payment_status"])
    return Response({"order": serialize_order(order), "message": "Order cancelled and inventory restored."})


@api_view(["POST"])
@permission_classes([permissions.IsAuthenticated])
def api_order_return(request, pk_or_number):
    order = _resolve_authorized_order(request, pk_or_number)
    if not order:
        return Response({"detail": "Order not found."}, status=status.HTTP_404_NOT_FOUND)
    if not order.can_return:
        return Response({"detail": "Only delivered orders are eligible for return."}, status=status.HTTP_400_BAD_REQUEST)
    reason = (request.data.get("reason") or "").strip()
    if not reason:
        return Response({"detail": "Return reason is required."}, status=status.HTTP_400_BAD_REQUEST)
    ReturnRequest.objects.create(
        order=order,
        user=request.user,
        reason=reason,
        details=(request.data.get("details") or "").strip(),
        refund_amount=order.total_amount,
    )
    update_order_status(order, Order.STATUS_RETURN_REQUESTED, f"Return requested: {reason}")
    return Response({"order": serialize_order(order), "message": "Return request submitted."})
