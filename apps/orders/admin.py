from django.contrib import admin
from apps.orders.models import Invoice, Order, OrderItem, ReturnRequest, Shipment


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    readonly_fields = ("product_title", "sku", "unit_price", "quantity", "line_total")


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ("order_number", "customer_name", "customer_email", "total_amount", "payment_method", "payment_status", "status", "created_at")
    list_filter = ("status", "payment_status", "payment_method")
    search_fields = ("order_number", "customer_name", "customer_email")
    inlines = [OrderItemInline]


admin.site.register(Shipment)
admin.site.register(ReturnRequest)
admin.site.register(Invoice)
