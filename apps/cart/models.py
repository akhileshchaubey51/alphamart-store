from decimal import Decimal
from django.conf import settings
from django.db import models
from apps.products.models import Product, ProductVariant


class Cart(models.Model):
    """Persistent shopping cart for authenticated users and guest sessions."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, null=True, blank=True, related_name="cart"
    )
    session_key = models.CharField(max_length=64, blank=True, db_index=True)
    coupon_code = models.CharField(max_length=40, blank=True)
    loyalty_points_to_redeem = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    @property
    def item_count(self):
        return sum(item.quantity for item in self.items.all())

    @property
    def subtotal(self):
        total = Decimal("0.00")
        for item in self.items.select_related("product", "variant"):
            total += item.line_total
        return total

    @property
    def original_subtotal(self):
        total = Decimal("0.00")
        for item in self.items.select_related("product", "variant"):
            total += item.product.original_price * item.quantity
        return total

    @property
    def product_savings(self):
        return max(Decimal("0.00"), self.original_subtotal - self.subtotal)

    def __str__(self):
        owner = self.user.username if self.user else self.session_key
        return f"Cart({owner})"


class CartItem(models.Model):
    """Line item inside a Cart with variant validation."""

    cart = models.ForeignKey(Cart, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey(Product, on_delete=models.CASCADE)
    variant = models.ForeignKey(ProductVariant, on_delete=models.SET_NULL, null=True, blank=True)
    quantity = models.PositiveIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["cart", "product", "variant"], name="unique_cart_product_variant")
        ]

    @property
    def unit_price(self):
        if self.variant:
            return self.variant.effective_price
        return self.product.discounted_price

    @property
    def line_total(self):
        return self.unit_price * self.quantity

    @property
    def available_stock(self):
        if self.variant:
            return self.variant.stock
        return self.product.total_stock

    def __str__(self):
        return f"{self.quantity}x {self.product.title}"
