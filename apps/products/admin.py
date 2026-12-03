from django.contrib import admin
from apps.products.models import Brand, Category, Inventory, Product, ProductImage, ProductVariant


class ProductImageInline(admin.TabularInline):
    model = ProductImage
    extra = 1


class ProductVariantInline(admin.TabularInline):
    model = ProductVariant
    extra = 1


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ("title", "sku", "category", "brand", "discounted_price", "average_rating", "is_active", "is_trending")
    list_filter = ("category", "brand", "is_active", "is_trending", "is_featured")
    search_fields = ("title", "sku", "description")
    prepopulated_fields = {"slug": ("title",)}
    inlines = [ProductImageInline, ProductVariantInline]


admin.site.register(Category)
admin.site.register(Brand)
admin.site.register(Inventory)
