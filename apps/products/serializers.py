from rest_framework import serializers
from apps.products.models import Brand, Category, Product, ProductImage, ProductVariant


class CategorySerializer(serializers.ModelSerializer):
    product_count = serializers.IntegerField(source="products.count", read_only=True)

    class Meta:
        model = Category
        fields = ["id", "name", "slug", "description", "icon_name", "is_featured", "product_count"]


class BrandSerializer(serializers.ModelSerializer):
    class Meta:
        model = Brand
        fields = ["id", "name", "slug"]


class ProductImageSerializer(serializers.ModelSerializer):
    url = serializers.CharField(read_only=True)

    class Meta:
        model = ProductImage
        fields = ["id", "url", "alt_text", "is_primary", "display_order"]


class ProductVariantSerializer(serializers.ModelSerializer):
    effective_price = serializers.DecimalField(max_digits=10, decimal_places=2, read_only=True)

    class Meta:
        model = ProductVariant
        fields = ["id", "name", "color", "color_hex", "size", "sku_suffix", "price_adjustment", "effective_price", "stock"]


class ProductListSerializer(serializers.ModelSerializer):
    category = CategorySerializer(read_only=True)
    brand = BrandSerializer(read_only=True)
    primary_image_url = serializers.CharField(read_only=True)
    discount_percentage = serializers.IntegerField(read_only=True)
    total_stock = serializers.IntegerField(read_only=True)
    in_stock = serializers.BooleanField(read_only=True)
    images = ProductImageSerializer(many=True, read_only=True)
    variants = ProductVariantSerializer(many=True, read_only=True)

    class Meta:
        model = Product
        fields = [
            "id", "title", "slug", "sku", "category", "brand", "short_description",
            "original_price", "discounted_price", "discount_percentage", "average_rating",
            "review_count", "purchase_count", "primary_image_url", "total_stock", "in_stock",
            "is_featured", "is_trending", "is_best_seller", "is_new_arrival", "tags", "images", "variants",
        ]


class ProductDetailSerializer(ProductListSerializer):
    class Meta(ProductListSerializer.Meta):
        fields = ProductListSerializer.Meta.fields + [
            "description", "specifications", "shipping_info", "delivery_estimate",
            "return_policy", "warranty_info", "view_count", "created_at",
        ]
