from django.db.models import Q
from django.shortcuts import get_object_or_404
from rest_framework import generics, permissions, status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from apps.products.models import Category, Product, ProductComparison
from apps.products.serializers import CategorySerializer, ProductDetailSerializer, ProductListSerializer
from apps.recommendations.engine import get_trending_products


class ProductListAPIView(generics.ListAPIView):
    serializer_class = ProductListSerializer
    permission_classes = [permissions.AllowAny]

    def get_queryset(self):
        qs = (
            Product.objects.filter(is_active=True)
            .select_related("category", "brand", "inventory")
            .prefetch_related("images", "variants")
        )
        params = self.request.query_params
        category = params.get("category")
        if category:
            qs = qs.filter(category__slug=category)
        brand = params.get("brand")
        if brand:
            qs = qs.filter(brand__slug=brand)
        min_price = params.get("min_price")
        if min_price:
            qs = qs.filter(discounted_price__gte=min_price)
        max_price = params.get("max_price")
        if max_price:
            qs = qs.filter(discounted_price__lte=max_price)
        min_rating = params.get("rating")
        if min_rating:
            qs = qs.filter(average_rating__gte=min_rating)
        in_stock = params.get("in_stock")
        if in_stock in ("1", "true", "yes"):
            qs = qs.filter(Q(variants__stock__gt=0) | Q(inventory__quantity_available__gt=0)).distinct()
        color = params.get("color")
        if color:
            qs = qs.filter(variants__color__iexact=color).distinct()
        size = params.get("size")
        if size:
            qs = qs.filter(variants__size__iexact=size).distinct()
        q = (params.get("q") or params.get("search") or "").strip()
        if q:
            qs = qs.filter(
                Q(title__icontains=q)
                | Q(description__icontains=q)
                | Q(sku__icontains=q)
                | Q(brand__name__icontains=q)
                | Q(category__name__icontains=q)
            ).distinct()

        sort = params.get("sort") or params.get("ordering") or "-created_at"
        sort_map = {
            "price_asc": "discounted_price",
            "price_desc": "-discounted_price",
            "popular": "-purchase_count",
            "newest": "-created_at",
            "rating": "-average_rating",
        }
        return qs.order_by(sort_map.get(sort, "-created_at"))


@api_view(["GET"])
@permission_classes([permissions.AllowAny])
def api_product_detail(request, pk_or_slug):
    if str(pk_or_slug).isdigit():
        product = get_object_or_404(Product, pk=int(pk_or_slug), is_active=True)
    else:
        product = get_object_or_404(Product, slug=pk_or_slug, is_active=True)
    return Response(ProductDetailSerializer(product).data)


@api_view(["GET"])
@permission_classes([permissions.AllowAny])
def api_category_list(request):
    cats = Category.objects.all().order_by("display_order", "name")
    return Response({"categories": CategorySerializer(cats, many=True).data})


@api_view(["GET"])
@permission_classes([permissions.AllowAny])
def api_product_search(request):
    q = (request.query_params.get("q") or "").strip()
    if not q:
        popular = get_trending_products(limit=6)
        return Response({
            "query": "",
            "results": ProductListSerializer(popular, many=True).data,
            "suggestions": ["MacBook", "AirPods", "Watch", "Sneakers", "Skincare", "Sunglasses"],
            "alternatives": [],
        })

    matches = list(
        Product.objects.filter(is_active=True)
        .filter(
            Q(title__icontains=q)
            | Q(category__name__icontains=q)
            | Q(brand__name__icontains=q)
            | Q(sku__icontains=q)
            | Q(description__icontains=q)
        )
        .select_related("category", "brand")
        .prefetch_related("images", "variants")
        .distinct()[:10]
    )
    alternatives = [] if matches else get_trending_products(limit=4)
    return Response({
        "query": q,
        "results": ProductListSerializer(matches, many=True).data,
        "suggestions": [p.title for p in matches[:5]],
        "alternatives": ProductListSerializer(alternatives, many=True).data,
    })


def _get_comparison(request):
    if not request.session.session_key:
        request.session.create()
    if request.user.is_authenticated:
        comp, _ = ProductComparison.objects.get_or_create(user=request.user)
    else:
        comp, _ = ProductComparison.objects.get_or_create(session_key=request.session.session_key, user__isnull=True)
    return comp


@api_view(["GET", "POST"])
@permission_classes([permissions.IsAuthenticated])
def api_compare(request):
    comp = _get_comparison(request)
    if request.method == "POST":
        product_id = request.data.get("product_id")
        product = get_object_or_404(Product, pk=product_id, is_active=True)
        if comp.products.filter(pk=product.pk).exists():
            comp.products.remove(product)
            action = "removed"
        else:
            if comp.products.count() >= 4:
                oldest = comp.products.first()
                if oldest:
                    comp.products.remove(oldest)
            comp.products.add(product)
            action = "added"
        return Response({"action": action, "count": comp.products.count()})

    items = comp.products.select_related("category", "brand").prefetch_related("images", "variants")
    return Response({"products": ProductDetailSerializer(items, many=True).data, "count": items.count()})
