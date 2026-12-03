import hashlib
import hmac
import json
from django.conf import settings
from django.shortcuts import get_object_or_404
from django.views.decorators.csrf import csrf_exempt
from rest_framework import permissions, status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from apps.orders.models import Order
from apps.orders.services import finalize_order_confirmation
from apps.payments.models import Payment, PaymentWebhookEvent
from apps.payments.services import create_gateway_payment, verify_and_capture_payment


@api_view(["POST"])
@permission_classes([permissions.IsAuthenticated])
def api_payment_create(request):
    order_id = request.data.get("order_id") or request.data.get("order_number")
    if str(order_id).isdigit():
        order = get_object_or_404(Order, pk=int(order_id))
    else:
        order = get_object_or_404(Order, order_number=order_id)

    gateway = (request.data.get("gateway") or order.payment_method or "razorpay").lower()
    try:
        payload = create_gateway_payment(order, gateway)
    except ValueError as exc:
        return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
    return Response(payload, status=status.HTTP_201_CREATED)


@api_view(["POST"])
@permission_classes([permissions.IsAuthenticated])
def api_payment_verify(request):
    data = request.data
    order_ref = data.get("order_id") or data.get("order_number")
    if str(order_ref).isdigit():
        order = get_object_or_404(Order, pk=int(order_ref))
    else:
        order = get_object_or_404(Order, order_number=order_ref)

    gateway = (data.get("gateway") or order.payment_method).lower()
    ok, msg = verify_and_capture_payment(
        order=order,
        gateway=gateway,
        gateway_order_id=data.get("gateway_order_id", ""),
        gateway_payment_id=data.get("gateway_payment_id", ""),
        gateway_signature=data.get("gateway_signature", ""),
        simulate_success=bool(data.get("simulate_success", False)),
    )
    if not ok:
        return Response({"verified": False, "detail": msg}, status=status.HTTP_400_BAD_REQUEST)
    return Response({"verified": True, "detail": msg, "order_number": order.order_number})


@csrf_exempt
@api_view(["POST"])
@permission_classes([permissions.AllowAny])
def api_payment_webhook(request):
    """Verified Razorpay / Stripe webhook handler."""
    raw_body = request.body
    rzp_sig = request.headers.get("X-Razorpay-Signature", "")
    stripe_sig = request.headers.get("Stripe-Signature", "")

    if rzp_sig:
        secret = settings.RAZORPAY_WEBHOOK_SECRET
        if not secret:
            return Response({"detail": "Razorpay webhook secret not configured."}, status=status.HTTP_400_BAD_REQUEST)
        expected = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, rzp_sig):
            return Response({"detail": "Invalid Razorpay webhook signature."}, status=status.HTTP_400_BAD_REQUEST)
        payload = json.loads(raw_body.decode("utf-8"))
        event_id = payload.get("event_id") or payload.get("payload", {}).get("payment", {}).get("entity", {}).get("id", "")
        event_type = payload.get("event", "unknown")
        evt, created = PaymentWebhookEvent.objects.get_or_create(
            event_id=f"rzp_{event_id or hash(raw_body)}",
            defaults={"gateway": "razorpay", "event_type": event_type, "payload": payload, "verified": True},
        )
        if created and event_type == "payment.captured":
            entity = payload.get("payload", {}).get("payment", {}).get("entity", {})
            gw_order_id = entity.get("order_id", "")
            payment = Payment.objects.filter(gateway_order_id=gw_order_id).select_related("order").first()
            if payment:
                payment.gateway_payment_id = entity.get("id", "")
                payment.status = "Captured"
                payment.save(update_fields=["gateway_payment_id", "status", "updated_at"])
                finalize_order_confirmation(payment.order, mark_paid=True)
                evt.processed = True
                evt.save(update_fields=["processed"])
        return Response({"status": "ok"})

    if stripe_sig:
        secret = settings.STRIPE_WEBHOOK_SECRET
        if not secret:
            return Response({"detail": "Stripe webhook secret not configured."}, status=status.HTTP_400_BAD_REQUEST)
        import stripe

        try:
            event = stripe.Webhook.construct_event(raw_body, stripe_sig, secret)
        except Exception:
            return Response({"detail": "Invalid Stripe webhook signature."}, status=status.HTTP_400_BAD_REQUEST)
        evt, created = PaymentWebhookEvent.objects.get_or_create(
            event_id=f"stripe_{event['id']}",
            defaults={"gateway": "stripe", "event_type": event["type"], "payload": dict(event), "verified": True},
        )
        if created and event["type"] == "payment_intent.succeeded":
            intent = event["data"]["object"]
            payment = Payment.objects.filter(gateway_order_id=intent["id"]).select_related("order").first()
            if payment:
                payment.status = "Captured"
                payment.save(update_fields=["status", "updated_at"])
                finalize_order_confirmation(payment.order, mark_paid=True)
                evt.processed = True
                evt.save(update_fields=["processed"])
        return Response({"status": "ok"})

    return Response({"detail": "Missing gateway signature header."}, status=status.HTTP_400_BAD_REQUEST)
