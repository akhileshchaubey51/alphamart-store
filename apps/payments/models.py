from decimal import Decimal
from django.db import models
from apps.orders.models import Order


class Payment(models.Model):
    """Payment transaction record (no raw card numbers or CVVs ever stored)."""

    STATUS_CHOICES = [
        ("Created", "Created"),
        ("Authorized", "Authorized"),
        ("Captured", "Captured"),
        ("Failed", "Failed"),
        ("Refunded", "Refunded"),
    ]
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="payments")
    gateway = models.CharField(max_length=20)
    gateway_order_id = models.CharField(max_length=120, blank=True, db_index=True)
    gateway_payment_id = models.CharField(max_length=120, blank=True, db_index=True)
    gateway_signature = models.CharField(max_length=255, blank=True)
    amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    currency = models.CharField(max_length=10, default="INR")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="Created")
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Payment({self.gateway} - {self.order.order_number} - {self.status})"


class PaymentWebhookEvent(models.Model):
    """Audit log of verified payment gateway webhook deliveries."""

    gateway = models.CharField(max_length=20)
    event_id = models.CharField(max_length=120, unique=True)
    event_type = models.CharField(max_length=80)
    payload = models.JSONField(default=dict)
    verified = models.BooleanField(default=False)
    processed = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Webhook({self.gateway}: {self.event_type})"
