import hashlib
import hmac
import uuid
from decimal import Decimal
from django.conf import settings
from apps.orders.models import Order
from apps.orders.services import finalize_order_confirmation
from apps.payments.models import Payment


def is_razorpay_configured() -> bool:
    return bool(settings.RAZORPAY_KEY_ID and settings.RAZORPAY_KEY_SECRET)


def is_stripe_configured() -> bool:
    return bool(settings.STRIPE_SECRET_KEY and settings.STRIPE_PUBLIC_KEY)


def create_gateway_payment(order: Order, gateway: str) -> dict:
    """Create a payment intent/order with Razorpay, Stripe, or COD.

    When live gateway credentials are absent in environment variables, returns an explicit
    `test_simulation: True` flag so the UI clearly identifies test/sandbox checkout instead
    of pretending to connect to a live payment provider.
    """
    amount_paise = int((order.total_amount * Decimal("100")).quantize(Decimal("1")))

    if gateway == Order.PAYMENT_COD:
        payment = Payment.objects.create(
            order=order,
            gateway="cod",
            gateway_order_id=f"COD-{order.order_number}",
            amount=order.total_amount,
            currency="INR",
            status="Authorized",
        )
        return {
            "gateway": "cod",
            "payment_id": payment.id,
            "order_number": order.order_number,
            "amount": str(order.total_amount),
            "configured": True,
            "test_simulation": False,
        }

    if gateway == Order.PAYMENT_RAZORPAY:
        if is_razorpay_configured():
            import razorpay

            client = razorpay.Client(auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET))
            rzp_order = client.order.create(
                {"amount": amount_paise, "currency": "INR", "receipt": order.order_number}
            )
            gw_order_id = rzp_order["id"]
            test_sim = False
        else:
            gw_order_id = f"order_dev_{uuid.uuid4().hex[:12]}"
            test_sim = True

        payment = Payment.objects.create(
            order=order,
            gateway="razorpay",
            gateway_order_id=gw_order_id,
            amount=order.total_amount,
            currency="INR",
            status="Created",
            metadata={"test_simulation": test_sim},
        )
        return {
            "gateway": "razorpay",
            "payment_id": payment.id,
            "gateway_order_id": gw_order_id,
            "key_id": settings.RAZORPAY_KEY_ID if not test_sim else "rzp_test_unconfigured",
            "amount_paise": amount_paise,
            "amount": str(order.total_amount),
            "currency": "INR",
            "order_number": order.order_number,
            "configured": not test_sim,
            "test_simulation": test_sim,
        }

    if gateway == Order.PAYMENT_STRIPE:
        if is_stripe_configured():
            import stripe

            stripe.api_key = settings.STRIPE_SECRET_KEY
            intent = stripe.PaymentIntent.create(
                amount=amount_paise,
                currency="inr",
                metadata={"order_number": order.order_number},
            )
            gw_order_id = intent["id"]
            client_secret = intent["client_secret"]
            test_sim = False
        else:
            gw_order_id = f"pi_dev_{uuid.uuid4().hex[:12]}"
            client_secret = ""
            test_sim = True

        payment = Payment.objects.create(
            order=order,
            gateway="stripe",
            gateway_order_id=gw_order_id,
            amount=order.total_amount,
            currency="INR",
            status="Created",
            metadata={"test_simulation": test_sim},
        )
        return {
            "gateway": "stripe",
            "payment_id": payment.id,
            "gateway_order_id": gw_order_id,
            "client_secret": client_secret,
            "public_key": settings.STRIPE_PUBLIC_KEY,
            "amount": str(order.total_amount),
            "currency": "INR",
            "order_number": order.order_number,
            "configured": not test_sim,
            "test_simulation": test_sim,
        }

    raise ValueError("Unsupported payment gateway.")


def verify_razorpay_signature(gateway_order_id: str, gateway_payment_id: str, signature: str, secret: str) -> bool:
    """Constant-time HMAC-SHA256 verification matching Razorpay specification."""
    if not (gateway_order_id and gateway_payment_id and signature and secret):
        return False
    payload = f"{gateway_order_id}|{gateway_payment_id}".encode("utf-8")
    expected = hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)


def verify_and_capture_payment(
    order: Order,
    gateway: str,
    gateway_order_id: str,
    gateway_payment_id: str,
    gateway_signature: str = "",
    simulate_success: bool = False,
) -> tuple[bool, str]:
    payment = Payment.objects.filter(order=order, gateway=gateway).order_by("-created_at").first()
    if not payment:
        return False, "Payment record not found."

    if gateway == "razorpay":
        if is_razorpay_configured():
            if not verify_razorpay_signature(
                gateway_order_id, gateway_payment_id, gateway_signature, settings.RAZORPAY_KEY_SECRET
            ):
                payment.status = "Failed"
                payment.save(update_fields=["status", "updated_at"])
                order.payment_status = "Failed"
                order.save(update_fields=["payment_status", "updated_at"])
                return False, "Invalid Razorpay payment signature."
        else:
            # Development simulation only permitted when DEBUG=True and payment was flagged test_simulation
            if not (settings.DEBUG and payment.metadata.get("test_simulation") and simulate_success):
                return False, "Razorpay credentials are not configured for live verification."
    elif gateway == "stripe":
        if is_stripe_configured():
            import stripe

            stripe.api_key = settings.STRIPE_SECRET_KEY
            intent = stripe.PaymentIntent.retrieve(gateway_order_id)
            if intent.get("status") != "succeeded":
                payment.status = "Failed"
                payment.save(update_fields=["status", "updated_at"])
                return False, "Stripe PaymentIntent has not succeeded."
        else:
            if not (settings.DEBUG and payment.metadata.get("test_simulation") and simulate_success):
                return False, "Stripe credentials are not configured for live verification."

    payment.gateway_payment_id = gateway_payment_id or f"pay_{uuid.uuid4().hex[:10]}"
    payment.gateway_signature = gateway_signature
    payment.status = "Captured"
    payment.save(update_fields=["gateway_payment_id", "gateway_signature", "status", "updated_at"])

    finalize_order_confirmation(order, mark_paid=True)
    return True, "Payment verified and order confirmed."
