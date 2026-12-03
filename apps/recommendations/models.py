from django.conf import settings
from django.db import models
from apps.products.models import Product


class UserProductInteraction(models.Model):
    """Tracks browsing, wishlist, cart, and purchase signals for AI recommendations."""

    ACTION_VIEW = "view"
    ACTION_WISHLIST = "wishlist"
    ACTION_CART = "cart"
    ACTION_PURCHASE = "purchase"
    ACTION_SEARCH = "search"

    ACTION_CHOICES = [
        (ACTION_VIEW, "View"),
        (ACTION_WISHLIST, "Wishlist"),
        (ACTION_CART, "Add to Cart"),
        (ACTION_PURCHASE, "Purchase"),
        (ACTION_SEARCH, "Search Click"),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, null=True, blank=True, related_name="interactions"
    )
    session_key = models.CharField(max_length=64, blank=True, db_index=True)
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="interactions")
    action = models.CharField(max_length=20, choices=ACTION_CHOICES, default=ACTION_VIEW)
    weight = models.FloatField(default=1.0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["user", "-created_at"]),
            models.Index(fields=["session_key", "-created_at"]),
            models.Index(fields=["product", "action"]),
        ]

    def __str__(self):
        return f"{self.action}:{self.product_id}"


class ProductRecommendation(models.Model):
    """Cached or computed recommendation log for analytics & performance metrics."""

    ALGORITHM_CHOICES = [
        ("content_based", "Content-Based Similarity"),
        ("collaborative", "Collaborative Filtering"),
        ("hybrid", "Hybrid AI Engine"),
        ("trending", "Trending Popularity"),
        ("budget", "Budget Optimizer"),
        ("frequently_bought", "Frequently Bought Together"),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, null=True, blank=True, related_name="recommendations"
    )
    source_product = models.ForeignKey(
        Product, on_delete=models.CASCADE, null=True, blank=True, related_name="source_recommendations"
    )
    recommended_product = models.ForeignKey(
        Product, on_delete=models.CASCADE, related_name="recommended_as"
    )
    algorithm = models.CharField(max_length=30, choices=ALGORITHM_CHOICES, default="hybrid")
    score = models.FloatField(default=0.0)
    was_clicked = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-score", "-created_at"]

    def __str__(self):
        return f"{self.algorithm} -> {self.recommended_product.title} ({self.score:.2f})"
