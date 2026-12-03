import uuid
from django.conf import settings
from django.db import models
from apps.products.models import Product, ProductVariant


class Wishlist(models.Model):
    """Persistent wishlist with share token support."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, null=True, blank=True, related_name="wishlist"
    )
    session_key = models.CharField(max_length=64, blank=True, db_index=True)
    share_token = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    @property
    def item_count(self):
        return self.items.count()

    def __str__(self):
        owner = self.user.username if self.user else self.session_key
        return f"Wishlist({owner})"


class WishlistItem(models.Model):
    """Saved product in a user's wishlist."""

    wishlist = models.ForeignKey(Wishlist, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey(Product, on_delete=models.CASCADE)
    variant = models.ForeignKey(ProductVariant, on_delete=models.SET_NULL, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["wishlist", "product"], name="unique_wishlist_product")
        ]

    def __str__(self):
        return f"WishlistItem({self.product.title})"
