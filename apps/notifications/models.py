from django.conf import settings
from django.db import models
from apps.products.models import Product


class Notification(models.Model):
    """In-app notification center items."""

    CATEGORY_CHOICES = [
        ("order", "Order Update"),
        ("promo", "Promotion"),
        ("loyalty", "Loyalty Reward"),
        ("alert", "Stock / Price Alert"),
        ("system", "System"),
    ]
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications")
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES, default="system")
    title = models.CharField(max_length=160)
    message = models.TextField()
    link = models.CharField(max_length=255, blank=True)
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["user", "is_read"])]

    def __str__(self):
        return f"Notification({self.user.username}: {self.title})"


class BackInStockSubscription(models.Model):
    """Customer subscription for back-in-stock notifications."""

    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="stock_subscriptions")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, null=True, blank=True)
    email = models.EmailField()
    notified = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["product", "email"], name="unique_stock_sub_product_email")
        ]


class PriceDropAlert(models.Model):
    """Customer subscription for price drop alerts."""

    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="price_alerts")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, null=True, blank=True)
    email = models.EmailField()
    target_price = models.DecimalField(max_digits=10, decimal_places=2)
    triggered = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
