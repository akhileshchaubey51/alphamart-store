import uuid
from decimal import Decimal
from django.conf import settings
from django.core.validators import MinValueValidator, MaxValueValidator
from django.db import models
from django.utils import timezone
from apps.products.models import Category, Product


class Coupon(models.Model):
    """Promo coupon codes with usage limits and minimum order thresholds."""

    TYPE_PERCENT = "percent"
    TYPE_FIXED = "fixed"
    TYPE_CHOICES = [
        (TYPE_PERCENT, "Percentage Off"),
        (TYPE_FIXED, "Fixed Amount Off (₹)"),
    ]

    code = models.CharField(max_length=40, unique=True)
    description = models.CharField(max_length=200, blank=True)
    discount_type = models.CharField(max_length=20, choices=TYPE_CHOICES, default=TYPE_PERCENT)
    discount_value = models.DecimalField(max_digits=10, decimal_places=2)
    min_order_amount = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    max_discount_amount = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    usage_limit = models.PositiveIntegerField(default=1000)
    used_count = models.PositiveIntegerField(default=0)
    valid_from = models.DateTimeField(default=timezone.now)
    valid_until = models.DateTimeField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def save(self, *args, **kwargs):
        self.code = self.code.strip().upper()
        super().save(*args, **kwargs)

    def is_valid_for_amount(self, subtotal: Decimal):
        now = timezone.now()
        if not self.is_active:
            return False, "This coupon is currently inactive."
        if self.valid_from and now < self.valid_from:
            return False, "This coupon is not active yet."
        if self.valid_until and now > self.valid_until:
            return False, "This coupon has expired."
        if self.used_count >= self.usage_limit:
            return False, "This coupon usage limit has been reached."
        if subtotal < self.min_order_amount:
            return False, f"Minimum order of ₹{self.min_order_amount} required for this coupon."
        return True, "Coupon applied."

    def compute_discount(self, subtotal: Decimal) -> Decimal:
        if self.discount_type == self.TYPE_PERCENT:
            amt = (subtotal * self.discount_value) / Decimal("100")
            if self.max_discount_amount:
                amt = min(amt, self.max_discount_amount)
        else:
            amt = self.discount_value
        return min(subtotal, amt.quantize(Decimal("0.01")))

    def __str__(self):
        return self.code


class Discount(models.Model):
    """Category or store-wide promotional discount rules."""

    name = models.CharField(max_length=120)
    category = models.ForeignKey(Category, on_delete=models.CASCADE, null=True, blank=True)
    percentage = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(90)])
    starts_at = models.DateTimeField(default=timezone.now)
    ends_at = models.DateTimeField(null=True, blank=True)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.name} ({self.percentage}%)"


class FlashSale(models.Model):
    """Time-boxed flash sale campaign with countdown and curated products."""

    title = models.CharField(max_length=160)
    subtitle = models.CharField(max_length=240, blank=True)
    discount_badge = models.CharField(max_length=40, default="UP TO 40% OFF")
    products = models.ManyToManyField(Product, related_name="flash_sales", blank=True)
    starts_at = models.DateTimeField(default=timezone.now)
    ends_at = models.DateTimeField()
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.title


class PromotionalBanner(models.Model):
    """Homepage and storefront promotional banners managed from Admin Dashboard."""

    title = models.CharField(max_length=160)
    subtitle = models.CharField(max_length=280, blank=True)
    badge_text = models.CharField(max_length=60, default="Limited Offer")
    cta_text = models.CharField(max_length=50, default="Shop Collection")
    cta_url = models.CharField(max_length=200, default="/products/")
    is_active = models.BooleanField(default=True)
    display_order = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["display_order", "-created_at"]


class GiftCard(models.Model):
    """Digital gift cards with balance tracking."""

    code = models.CharField(max_length=24, unique=True, blank=True)
    initial_balance = models.DecimalField(max_digits=10, decimal_places=2)
    remaining_balance = models.DecimalField(max_digits=10, decimal_places=2)
    recipient_email = models.EmailField(blank=True)
    purchased_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def save(self, *args, **kwargs):
        if not self.code:
            self.code = f"GIFT-{uuid.uuid4().hex[:8].upper()}"
        super().save(*args, **kwargs)


class AISettings(models.Model):
    """Admin-configurable AI recommendation & assistant switches (secrets remain in env)."""

    enable_recommendations = models.BooleanField(default=True)
    enable_collaborative_filtering = models.BooleanField(default=True)
    enable_ai_assistant = models.BooleanField(default=True)
    ai_provider = models.CharField(max_length=40, default="gemini")
    ai_model_name = models.CharField(max_length=80, default="gemini-2.5-flash")
    assistant_persona = models.CharField(
        max_length=160, default="Helpful, concise shopping concierge for AlphaMart"
    )
    recommendation_limit = models.PositiveSmallIntegerField(default=8)
    updated_at = models.DateTimeField(auto_now=True)

    @classmethod
    def get_active(cls):
        obj = cls.objects.first()
        if not obj:
            obj = cls.objects.create(
                ai_provider=settings.AI_PROVIDER,
                ai_model_name=settings.AI_MODEL,
            )
        return obj
