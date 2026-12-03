from datetime import timedelta
from decimal import Decimal
from io import BytesIO
from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas

from apps.cart.services import calculate_cart_totals
from apps.dashboard.models import Coupon
from apps.loyalty.models import LoyaltyTransaction
from apps.loyalty.services import award_points, calculate_order_points, redeem_points
from apps.notifications.models import Notification
from apps.orders.models import Invoice, Order, OrderItem, Shipment
from apps.products.models import Inventory, ProductVariant
from apps.recommendations.models import UserProductInteraction


@transaction.atomic
def create_order_from_cart(
    cart,
    user,
    customer_name: str,
    customer_email: str,
    customer_phone: str,
    shipping_address: dict,
    delivery_method: str = Order.DELIVERY_STANDARD,
    payment_method: str = Order.PAYMENT_RAZORPAY,
    idempotency_key: str = None,
    notes: str = "",
):
    """Create order atomically with row-level inventory locks and duplicate prevention."""
    if idempotency_key:
        existing = Order.objects.filter(idempotency_key=idempotency_key).first()
        if existing:
            return existing

    items = list(cart.items.select_related("product", "variant").order_by("id"))
    if not items:
        raise ValueError("Your shopping cart is empty.")

    # Lock inventory/variants in deterministic order to prevent overselling and deadlocks
    for item in items:
        if item.variant_id:
            variant = ProductVariant.objects.select_for_update().get(pk=item.variant_id)
            if variant.stock < item.quantity:
                raise ValueError(f"Only {variant.stock} unit(s) available for {item.product.title} ({variant.name}).")
        else:
            inv = Inventory.objects.select_for_update().get(product=item.product)
            if inv.quantity_available < item.quantity:
                raise ValueError(f"Only {inv.quantity_available} unit(s) available for {item.product.title}.")

    totals = calculate_cart_totals(cart, delivery_method=delivery_method, user=user)
    combined_discount = totals["coupon_discount"] + totals["tier_discount"]

    initial_status = Order.STATUS_CONFIRMED if payment_method == Order.PAYMENT_COD else Order.STATUS_PENDING
    order = Order.objects.create(
        idempotency_key=idempotency_key or None,
        user=user if user and user.is_authenticated else None,
        customer_name=customer_name,
        customer_email=customer_email,
        customer_phone=customer_phone,
        shipping_address=shipping_address,
        delivery_method=delivery_method,
        payment_method=payment_method,
        payment_status="Pending",
        status=initial_status,
        subtotal=totals["subtotal"],
        discount_amount=combined_discount,
        loyalty_discount=totals["loyalty_discount"],
        loyalty_points_used=totals["loyalty_points_used"],
        shipping_amount=totals["shipping_amount"],
        tax_amount=totals["tax_amount"],
        total_amount=totals["total_amount"],
        coupon_code=totals["coupon_code"],
        notes=notes,
        status_history=[
            {
                "status": initial_status,
                "timestamp": timezone.now().isoformat(),
                "note": "Order placed successfully.",
            }
        ],
    )

    for item in items:
        unit_price = item.unit_price
        line_total = (unit_price * item.quantity).quantize(Decimal("0.01"))
        OrderItem.objects.create(
            order=order,
            product=item.product,
            variant=item.variant,
            product_title=item.product.title,
            variant_name=item.variant.name if item.variant else "",
            sku=f"{item.product.sku}{('-' + item.variant.sku_suffix) if (item.variant and item.variant.sku_suffix) else ''}",
            unit_price=unit_price,
            quantity=item.quantity,
            line_total=line_total,
            image_url=item.product.primary_image_url,
        )

        # Decrement inventory and increment purchase count
        if item.variant_id:
            variant = ProductVariant.objects.select_for_update().get(pk=item.variant_id)
            variant.stock = max(0, variant.stock - item.quantity)
            variant.save(update_fields=["stock", "updated_at"])
            inv = Inventory.objects.select_for_update().filter(product=item.product).first()
            if inv:
                inv.sync_from_variants()
        else:
            inv = Inventory.objects.select_for_update().get(product=item.product)
            inv.quantity_available = max(0, inv.quantity_available - item.quantity)
            inv.save(update_fields=["quantity_available", "updated_at"])

        item.product.purchase_count += item.quantity
        item.product.save(update_fields=["purchase_count"])

        UserProductInteraction.objects.create(
            user=user if user and user.is_authenticated else None,
            session_key=cart.session_key or "",
            product=item.product,
            action=UserProductInteraction.ACTION_PURCHASE,
            weight=5.0,
        )

    if totals["coupon_code"]:
        coupon = Coupon.objects.select_for_update().filter(code=totals["coupon_code"]).first()
        if coupon:
            coupon.used_count += 1
            coupon.save(update_fields=["used_count"])

    if user and user.is_authenticated and totals["loyalty_points_used"] > 0:
        redeem_points(
            user=user,
            points=totals["loyalty_points_used"],
            description=f"Redeemed on Order {order.order_number}",
            reference_id=f"ORD-REDEEM-{order.order_number}",
        )

    eta_days = 2 if delivery_method == Order.DELIVERY_EXPRESS else 4
    Shipment.objects.create(
        order=order,
        estimated_delivery=(timezone.now() + timedelta(days=eta_days)).date(),
        tracking_events=[
            {
                "status": initial_status,
                "location": "AlphaMart Fulfillment Hub",
                "timestamp": timezone.now().isoformat(),
                "note": "Order received and queued for fulfillment.",
            }
        ],
    )
    Invoice.objects.create(order=order)

    if payment_method == Order.PAYMENT_COD:
        finalize_order_confirmation(order, mark_paid=False)

    # Clear cart after successful creation
    cart.items.all().delete()
    cart.coupon_code = ""
    cart.loyalty_points_to_redeem = 0
    cart.save(update_fields=["coupon_code", "loyalty_points_to_redeem", "updated_at"])
    return order


def finalize_order_confirmation(order: Order, mark_paid: bool = True):
    """Award loyalty points, notify customer, and send confirmation email."""
    if mark_paid and order.payment_status != "Paid":
        order.payment_status = "Paid"
    if order.status == Order.STATUS_PENDING:
        update_order_status(order, Order.STATUS_CONFIRMED, "Payment verified and order confirmed.")
    else:
        order.save(update_fields=["payment_status", "updated_at"])

    if order.user and order.loyalty_points_earned == 0:
        pts = calculate_order_points(order.subtotal)
        if pts > 0:
            order.loyalty_points_earned = pts
            order.save(update_fields=["loyalty_points_earned"])
            award_points(
                user=order.user,
                points=pts,
                tx_type=LoyaltyTransaction.TX_EARN,
                description=f"Reward points for Order {order.order_number}",
                reference_id=f"ORD-EARN-{order.order_number}",
            )

    if order.user:
        Notification.objects.create(
            user=order.user,
            category="order",
            title=f"Order {order.order_number} Confirmed",
            message=f"Your order of ₹{order.total_amount} has been confirmed and is being prepared.",
            link=f"/orders/{order.order_number}/",
        )

    try:
        send_mail(
            subject=f"Order Confirmation - {order.order_number} | {settings.SITE_NAME}",
            message=(
                f"Hi {order.customer_name},\n\n"
                f"Thank you for shopping with {settings.SITE_NAME}!\n"
                f"Order Number: {order.order_number}\n"
                f"Total Payable: ₹{order.total_amount}\n"
                f"Status: {order.status}\n\n"
                f"Track your order at: {settings.SITE_URL}/orders/{order.order_number}/"
            ),
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[order.customer_email],
            fail_silently=True,
        )
    except Exception:
        pass


def update_order_status(order: Order, new_status: str, note: str = ""):
    order.status = new_status
    history = list(order.status_history or [])
    history.append({
        "status": new_status,
        "timestamp": timezone.now().isoformat(),
        "note": note or f"Order status updated to {new_status}.",
    })
    order.status_history = history
    order.save(update_fields=["status", "status_history", "updated_at"])

    shipment = getattr(order, "shipment", None)
    if shipment:
        events = list(shipment.tracking_events or [])
        events.append({
            "status": new_status,
            "location": "AlphaMart Logistics Network",
            "timestamp": timezone.now().isoformat(),
            "note": note or f"Shipment moved to {new_status}.",
        })
        shipment.tracking_events = events
        if new_status == Order.STATUS_SHIPPED and not shipment.shipped_at:
            shipment.shipped_at = timezone.now()
        if new_status == Order.STATUS_DELIVERED and not shipment.delivered_at:
            shipment.delivered_at = timezone.now()
        shipment.save()

    if order.user:
        Notification.objects.create(
            user=order.user,
            category="order",
            title=f"Order {order.order_number}: {new_status}",
            message=note or f"Your order is now {new_status}.",
            link=f"/orders/{order.order_number}/",
        )


def generate_invoice_pdf(order: Order) -> bytes:
    """Generate clean branded PDF invoice using ReportLab."""
    buffer = BytesIO()
    p = canvas.Canvas(buffer, pagesize=A4)
    width, height = A4

    # Header bar
    p.setFillColor(colors.HexColor("#16A34A"))
    p.rect(0, height - 34 * mm, width, 34 * mm, fill=1, stroke=0)
    p.setFillColor(colors.white)
    p.setFont("Helvetica-Bold", 20)
    p.drawString(20 * mm, height - 18 * mm, f"{settings.SITE_NAME} Tax Invoice")
    p.setFont("Helvetica", 10)
    p.drawString(20 * mm, height - 25 * mm, settings.SITE_TAGLINE)

    inv_no = getattr(getattr(order, "invoice", None), "invoice_number", f"INV-{order.order_number}")
    p.drawRightString(width - 20 * mm, height - 18 * mm, f"Invoice: {inv_no}")
    p.drawRightString(width - 20 * mm, height - 25 * mm, f"Order: {order.order_number}")

    y = height - 48 * mm
    p.setFillColor(colors.HexColor("#1E293B"))
    p.setFont("Helvetica-Bold", 11)
    p.drawString(20 * mm, y, "Billed & Shipped To:")
    p.drawRightString(width - 20 * mm, y, f"Date: {order.created_at.strftime('%d %b %Y')}")
    y -= 6 * mm
    p.setFont("Helvetica", 10)
    addr = order.shipping_address or {}
    p.drawString(20 * mm, y, f"{order.customer_name} ({order.customer_phone})")
    p.drawRightString(width - 20 * mm, y, f"Payment: {order.get_payment_method_display()} ({order.payment_status})")
    y -= 5 * mm
    p.drawString(20 * mm, y, f"{addr.get('line1', '')} {addr.get('line2', '')}".strip())
    y -= 5 * mm
    p.drawString(20 * mm, y, f"{addr.get('city', '')}, {addr.get('state', '')} - {addr.get('postal_code', '')}")

    y -= 14 * mm
    p.setFillColor(colors.HexColor("#F0FDF4"))
    p.rect(20 * mm, y - 2 * mm, width - 40 * mm, 8 * mm, fill=1, stroke=0)
    p.setFillColor(colors.HexColor("#1E293B"))
    p.setFont("Helvetica-Bold", 10)
    p.drawString(22 * mm, y, "Item")
    p.drawRightString(128 * mm, y, "Qty")
    p.drawRightString(158 * mm, y, "Unit Price")
    p.drawRightString(width - 22 * mm, y, "Total")

    y -= 8 * mm
    p.setFont("Helvetica", 9.5)
    for item in order.items.all():
        title = item.product_title[:48]
        if item.variant_name:
            title += f" ({item.variant_name[:18]})"
        p.drawString(22 * mm, y, title)
        p.drawRightString(128 * mm, y, str(item.quantity))
        p.drawRightString(158 * mm, y, f"INR {item.unit_price}")
        p.drawRightString(width - 22 * mm, y, f"INR {item.line_total}")
        y -= 6.5 * mm
        if y < 45 * mm:
            p.showPage()
            y = height - 30 * mm

    y -= 6 * mm
    p.setStrokeColor(colors.HexColor("#E2E8F0"))
    p.line(20 * mm, y, width - 20 * mm, y)
    y -= 8 * mm
    summary_rows = [
        ("Subtotal", f"INR {order.subtotal}"),
        ("Discounts & Loyalty", f"-INR {order.discount_amount + order.loyalty_discount}"),
        ("Shipping", f"INR {order.shipping_amount}"),
        ("GST (18%)", f"INR {order.tax_amount}"),
    ]
    for label, val in summary_rows:
        p.setFont("Helvetica", 10)
        p.drawRightString(158 * mm, y, label)
        p.drawRightString(width - 22 * mm, y, val)
        y -= 6 * mm

    p.setFont("Helvetica-Bold", 12)
    p.setFillColor(colors.HexColor("#16A34A"))
    p.drawRightString(158 * mm, y, "Grand Total")
    p.drawRightString(width - 22 * mm, y, f"INR {order.total_amount}")

    p.setFillColor(colors.HexColor("#64748B"))
    p.setFont("Helvetica", 8.5)
    p.drawString(20 * mm, 16 * mm, f"Generated electronically by {settings.SITE_NAME} | Support: {settings.SUPPORT_EMAIL}")

    p.showPage()
    p.save()
    return buffer.getvalue()
