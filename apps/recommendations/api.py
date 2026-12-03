from decimal import Decimal, InvalidOperation
from django.shortcuts import get_object_or_404
from rest_framework import permissions, status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from apps.products.models import Product
from apps.products.serializers import ProductListSerializer
from apps.recommendations.engine import (
    get_budget_recommendations,
    get_frequently_bought_together,
    get_personalized_recommendations,
    get_recently_viewed,
    get_similar_products,
    get_trending_products,
)


@api_view(["GET"])
@permission_classes([permissions.AllowAny])
def api_recommendations_personalized(request):
    skey = request.session.session_key or ""
    limit = min(int(request.query_params.get("limit", 8)), 16)
    products = get_personalized_recommendations(user=request.user, session_key=skey, limit=limit)
    return Response({"algorithm": "hybrid", "products": ProductListSerializer(products, many=True).data})


@api_view(["GET"])
@permission_classes([permissions.AllowAny])
def api_recommendations_trending(request):
    limit = min(int(request.query_params.get("limit", 8)), 16)
    products = get_trending_products(limit=limit)
    return Response({"algorithm": "trending", "products": ProductListSerializer(products, many=True).data})


@api_view(["GET"])
@permission_classes([permissions.AllowAny])
def api_recommendations_similar(request, product_id):
    product = get_object_or_404(Product, pk=product_id, is_active=True)
    limit = min(int(request.query_params.get("limit", 6)), 12)
    products = get_similar_products(product, limit=limit)
    return Response({"algorithm": "content_based", "products": ProductListSerializer(products, many=True).data})


@api_view(["GET"])
@permission_classes([permissions.AllowAny])
def api_recommendations_frequently_bought(request):
    product_id = request.query_params.get("product_id")
    product = Product.objects.filter(pk=product_id, is_active=True).first() if product_id else None
    limit = min(int(request.query_params.get("limit", 4)), 8)
    products = get_frequently_bought_together(product=product, limit=limit)
    return Response({"algorithm": "collaborative_bundle", "products": ProductListSerializer(products, many=True).data})


@api_view(["GET"])
@permission_classes([permissions.AllowAny])
def api_recommendations_budget(request):
    raw_max = request.query_params.get("max_budget") or request.query_params.get("budget") or "2000"
    raw_min = request.query_params.get("min_budget") or "0"
    category = (request.query_params.get("category") or "").strip()
    try:
        max_b = Decimal(raw_max)
        min_b = Decimal(raw_min)
    except InvalidOperation:
        return Response({"detail": "Invalid budget value."}, status=status.HTTP_400_BAD_REQUEST)
    products = get_budget_recommendations(max_budget=max_b, min_budget=min_b, category_slug=category, limit=8)
    return Response({
        "algorithm": "budget",
        "max_budget": str(max_b),
        "products": ProductListSerializer(products, many=True).data,
    })


@api_view(["GET"])
@permission_classes([permissions.AllowAny])
def api_recommendations_recently_viewed(request):
    skey = request.session.session_key or ""
    products = get_recently_viewed(user=request.user, session_key=skey, limit=6)
    return Response({"products": ProductListSerializer(products, many=True).data})
