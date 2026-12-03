from django.contrib.auth.decorators import login_required
from django.http import HttpResponse, Http404
from django.shortcuts import get_object_or_404, render
from apps.orders.models import Order
from apps.orders.services import generate_invoice_pdf


def _authorized_order(request, order_number):
    order = get_object_or_404(Order.objects.prefetch_related("items").select_related("shipment", "invoice"), order_number=order_number)
    if request.user.is_authenticated and (order.user_id == request.user.id or request.user.is_staff):
        return order
    if order.order_number in request.session.get("guest_orders", []):
        return order
    raise Http404("Order not found")


@login_required
def order_list_view(request):
    orders = Order.objects.filter(user=request.user).prefetch_related("items").select_related("shipment")
    return render(request, "orders/order_list.html", {"orders": orders})


@login_required
def order_detail_view(request, order_number):
    order = _authorized_order(request, order_number)
    timeline_steps = [
        Order.STATUS_PENDING,
        Order.STATUS_CONFIRMED,
        Order.STATUS_PROCESSING,
        Order.STATUS_PACKED,
        Order.STATUS_SHIPPED,
        Order.STATUS_OUT_FOR_DELIVERY,
        Order.STATUS_DELIVERED,
    ]
    current_idx = timeline_steps.index(order.status) if order.status in timeline_steps else -1
    return render(request, "orders/order_detail.html", {
        "order": order,
        "timeline_steps": timeline_steps,
        "current_idx": current_idx,
    })


@login_required
def order_invoice_view(request, order_number):
    order = _authorized_order(request, order_number)
    pdf_bytes = generate_invoice_pdf(order)
    resp = HttpResponse(pdf_bytes, content_type="application/pdf")
    resp["Content-Disposition"] = f'attachment; filename="Invoice-{order.order_number}.pdf"'
    return resp
