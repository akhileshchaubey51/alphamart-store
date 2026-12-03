from decimal import Decimal
from django.conf import settings
from django.core.validators import MinValueValidator, MaxValueValidator
from django.db import models
from django.utils.text import slugify


class Category(models.Model):
    """Product category with hierarchy, icon, and SEO metadata."""

    name = models.CharField(max_length=120, unique=True)
    slug = models.SlugField(max_length=140, unique=True, blank=True)
    description = models.TextField(blank=True)
    icon_name = models.CharField(max_length=50, default="sparkles")
    image = models.ImageField(upload_to="categories/", blank=True, null=True)
    parent = models.ForeignKey(
        "self", on_delete=models.SET_NULL, null=True, blank=True, related_name="children"
    )
    is_featured = models.BooleanField(default=True)
    display_order = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name_plural = "Categories"
        ordering = ["display_order", "name"]
        indexes = [models.Index(fields=["slug", "is_featured"])]

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name


class Brand(models.Model):
    """Product brand metadata."""

    name = models.CharField(max_length=120, unique=True)
    slug = models.SlugField(max_length=140, unique=True, blank=True)
    description = models.TextField(blank=True)
    website = models.URLField(blank=True)
    is_featured = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name


class Product(models.Model):
    """Core store product with pricing, specs, ratings, and SEO fields."""

    title = models.CharField(max_length=220)
    slug = models.SlugField(max_length=240, unique=True, blank=True)
    sku = models.CharField(max_length=64, unique=True)
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="products")
    brand = models.ForeignKey(Brand, on_delete=models.PROTECT, related_name="products")
    short_description = models.CharField(max_length=300, blank=True)
    description = models.TextField()
    original_price = models.DecimalField(
        max_digits=10, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))]
    )
    discounted_price = models.DecimalField(
        max_digits=10, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))]
    )
    tags = models.JSONField(default=list, blank=True)
    specifications = models.JSONField(default=dict, blank=True)
    shipping_info = models.CharField(max_length=220, default="Free express delivery on orders above ₹999")
    delivery_estimate = models.CharField(max_length=120, default="2-4 business days")
    return_policy = models.CharField(max_length=220, default="30-day hassle-free returns & instant replacement")
    warranty_info = models.CharField(max_length=220, default="1-year official brand warranty")
    average_rating = models.DecimalField(
        max_digits=3,
        decimal_places=2,
        default=Decimal("4.50"),
        validators=[MinValueValidator(0), MaxValueValidator(5)],
    )
    review_count = models.PositiveIntegerField(default=0)
    view_count = models.PositiveIntegerField(default=0)
    purchase_count = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    is_featured = models.BooleanField(default=False)
    is_trending = models.BooleanField(default=False)
    is_best_seller = models.BooleanField(default=False)
    is_new_arrival = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["slug"]),
            models.Index(fields=["sku"]),
            models.Index(fields=["is_active", "is_trending"]),
            models.Index(fields=["is_active", "is_best_seller"]),
            models.Index(fields=["discounted_price"]),
            models.Index(fields=["category", "is_active"]),
        ]

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(self.title)[:200]
            slug = base
            counter = 1
            while Product.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                slug = f"{base}-{counter}"
                counter += 1
            self.slug = slug
        if self.discounted_price > self.original_price:
            self.original_price = self.discounted_price
        super().save(*args, **kwargs)

    @property
    def discount_percentage(self):
        if self.original_price and self.original_price > self.discounted_price:
            pct = ((self.original_price - self.discounted_price) / self.original_price) * Decimal("100")
            return int(round(pct))
        return 0

    @property
    def primary_image_url(self):
        img = self.images.order_by("-is_primary", "display_order", "id").first()
        if img and img.image:
            return img.image.url
        if img and img.external_url:
            return img.external_url
        return "/static/images/product-placeholder.svg"

    @property
    def total_stock(self):
        variants = self.variants.filter(is_active=True)
        if variants.exists():
            return sum(v.stock for v in variants)
        inv = getattr(self, "inventory", None)
        return inv.quantity_available if inv else 0

    @property
    def in_stock(self):
        return self.total_stock > 0

    def __str__(self):
        return self.title


class ProductImage(models.Model):
    """Multiple real-world product photographs per product."""

    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="images")
    image = models.ImageField(upload_to="products/", blank=True, null=True)
    external_url = models.URLField(blank=True)
    alt_text = models.CharField(max_length=220, blank=True)
    is_primary = models.BooleanField(default=False)
    display_order = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-is_primary", "display_order", "id"]

    @property
    def url(self):
        if self.image:
            return self.image.url
        return self.external_url or "/static/images/product-placeholder.svg"

    def __str__(self):
        return f"Image({self.product.title})"


class ProductVariant(models.Model):
    """Size, color, storage, or style variants with independent stock."""

    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="variants")
    name = models.CharField(max_length=120, help_text="e.g. Mint Green / M")
    color = models.CharField(max_length=60, blank=True)
    color_hex = models.CharField(max_length=12, blank=True, default="#16A34A")
    size = models.CharField(max_length=40, blank=True)
    sku_suffix = models.CharField(max_length=40, blank=True)
    price_adjustment = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    stock = models.PositiveIntegerField(default=15)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["id"]
        constraints = [
            models.UniqueConstraint(fields=["product", "color", "size"], name="unique_product_variant_color_size")
        ]

    @property
    def effective_price(self):
        return max(Decimal("1.00"), self.product.discounted_price + self.price_adjustment)

    def __str__(self):
        return f"{self.product.title} ({self.name})"


class Inventory(models.Model):
    """Central inventory record for stock thresholds and restock tracking."""

    product = models.OneToOneField(Product, on_delete=models.CASCADE, related_name="inventory")
    quantity_available = models.PositiveIntegerField(default=25)
    reserved_quantity = models.PositiveIntegerField(default=0)
    low_stock_threshold = models.PositiveIntegerField(default=5)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name_plural = "Inventories"

    @property
    def is_low_stock(self):
        return self.quantity_available <= self.low_stock_threshold

    def sync_from_variants(self):
        variants = self.product.variants.filter(is_active=True)
        if variants.exists():
            self.quantity_available = sum(v.stock for v in variants)
            self.save(update_fields=["quantity_available", "updated_at"])

    def __str__(self):
        return f"Inventory({self.product.sku}: {self.quantity_available})"


class ProductComparison(models.Model):
    """Persistent product comparison list per user or session."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, null=True, blank=True, related_name="comparisons"
    )
    session_key = models.CharField(max_length=64, blank=True, db_index=True)
    products = models.ManyToManyField(Product, related_name="compared_in", blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        owner = self.user.username if self.user else self.session_key
        return f"Comparison({owner})"
