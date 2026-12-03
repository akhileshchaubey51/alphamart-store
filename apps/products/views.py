from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import get_object_or_404, render
from django.utils import timezone

from apps.dashboard.models import FlashSale, PromotionalBanner
from apps.products.models import Brand, Category, Product, ProductComparison, ProductVariant
from apps.recommendations.engine import (
    get_budget_recommendations,
    get_frequently_bought_together,
    get_personalized_recommendations,
    get_recently_viewed,
    get_similar_products,
    get_trending_products,
)
from apps.recommendations.models import UserProductInteraction


def home_view(request):
    if not request.session.session_key:
        request.session.create()
    skey = request.session.session_key

    categories = Category.objects.filter(is_featured=True).order_by("display_order", "name")[:8]
    trending = get_trending_products(limit=8)
    best_sellers = Product.objects.filter(is_active=True, is_best_seller=True).select_related("category", "brand").prefetch_related("images", "variants")[:8]
    new_arrivals = Product.objects.filter(is_active=True, is_new_arrival=True).select_related("category", "brand").prefetch_related("images", "variants")[:8]
    featured = Product.objects.filter(is_active=True, is_featured=True).select_related("category", "brand").prefetch_related("images", "variants")[:4]
    personalized = get_personalized_recommendations(user=request.user, session_key=skey, limit=8)
    frequently_bought = get_frequently_bought_together(limit=4)
    recently_viewed = get_recently_viewed(user=request.user, session_key=skey, limit=4)
    budget_picks = get_budget_recommendations(max_budget=3000, limit=4)
    flash_sale = FlashSale.objects.filter(is_active=True, ends_at__gt=timezone.now()).prefetch_related("products__images", "products__category", "products__brand").first()
    banners = PromotionalBanner.objects.filter(is_active=True)[:3]

    return render(request, "storefront/home.html", {
        "categories": categories,
        "trending_products": trending,
        "best_sellers": best_sellers,
        "new_arrivals": new_arrivals,
        "featured_products": featured,
        "personalized_products": personalized,
        "frequently_bought": frequently_bought,
        "recently_viewed": recently_viewed,
        "budget_picks": budget_picks,
        "flash_sale": flash_sale,
        "banners": banners,
    })


def product_list_view(request):
    qs = (
        Product.objects.filter(is_active=True)
        .select_related("category", "brand", "inventory")
        .prefetch_related("images", "variants")
    )
    active_filters = {}

    category_slug = (request.GET.get("category") or "").strip()
    if category_slug:
        qs = qs.filter(category__slug=category_slug)
        active_filters["category"] = category_slug

    brand_slug = (request.GET.get("brand") or "").strip()
    if brand_slug:
        qs = qs.filter(brand__slug=brand_slug)
        active_filters["brand"] = brand_slug

    min_price = (request.GET.get("min_price") or "").strip()
    if min_price:
        qs = qs.filter(discounted_price__gte=min_price)
        active_filters["min_price"] = min_price

    max_price = (request.GET.get("max_price") or "").strip()
    if max_price:
        qs = qs.filter(discounted_price__lte=max_price)
        active_filters["max_price"] = max_price

    min_rating = (request.GET.get("rating") or "").strip()
    if min_rating:
        qs = qs.filter(average_rating__gte=min_rating)
        active_filters["rating"] = min_rating

    in_stock = (request.GET.get("in_stock") or "").strip()
    if in_stock in ("1", "true", "on"):
        qs = qs.filter(Q(variants__stock__gt=0) | Q(inventory__quantity_available__gt=0)).distinct()
        active_filters["in_stock"] = "1"

    color = (request.GET.get("color") or "").strip()
    if color:
        qs = qs.filter(variants__color__iexact=color).distinct()
        active_filters["color"] = color

    size = (request.GET.get("size") or "").strip()
    if size:
        qs = qs.filter(variants__size__iexact=size).distinct()
        active_filters["size"] = size

    q = (request.GET.get("q") or "").strip()
    if q:
        qs = qs.filter(
            Q(title__icontains=q)
            | Q(description__icontains=q)
            | Q(sku__icontains=q)
            | Q(brand__name__icontains=q)
            | Q(category__name__icontains=q)
        ).distinct()
        active_filters["q"] = q

    sort = (request.GET.get("sort") or "popular").strip()
    sort_map = {
        "price_asc": "discounted_price",
        "price_desc": "-discounted_price",
        "popular": "-purchase_count",
        "newest": "-created_at",
        "rating": "-average_rating",
    }
    qs = qs.order_by(sort_map.get(sort, "-purchase_count"))

    paginator = Paginator(qs, 12)
    page_obj = paginator.get_page(request.GET.get("page"))

    colors = list(ProductVariant.objects.exclude(color="").values_list("color", flat=True).distinct()[:12])
    sizes = list(ProductVariant.objects.exclude(size="").values_list("size", flat=True).distinct()[:12])

    return render(request, "products/product_list.html", {
        "page_obj": page_obj,
        "products": page_obj.object_list,
        "total_count": paginator.count,
        "categories": Category.objects.all().order_by("display_order", "name"),
        "brands": Brand.objects.all().order_by("name"),
        "colors": colors,
        "sizes": sizes,
        "active_filters": active_filters,
        "current_sort": sort,
        "fallback_recommendations": get_trending_products(limit=4) if paginator.count == 0 else [],
    })


def product_detail_view(request, slug):
    product = get_object_or_404(
        Product.objects.select_related("category", "brand", "inventory").prefetch_related("images", "variants", "reviews__user", "questions__answers"),
        slug=slug,
        is_active=True,
    )
    if not request.session.session_key:
        request.session.create()

    product.view_count += 1
    product.save(update_fields=["view_count"])
    UserProductInteraction.objects.create(
        user=request.user if request.user.is_authenticated else None,
        session_key=request.session.session_key or "",
        product=product,
        action=UserProductInteraction.ACTION_VIEW,
        weight=1.0,
    )

    similar_products = get_similar_products(product, limit=4)
    frequently_bought = get_frequently_bought_together(product=product, limit=4)
    recently_viewed = [p for p in get_recently_viewed(user=request.user, session_key=request.session.session_key or "", limit=5) if p.id != product.id][:4]

    reviews = product.reviews.filter(is_approved=True).select_related("user")
    questions = product.questions.prefetch_related("answers__user").select_related("user")[:10]

    can_review = False
    if request.user.is_authenticated:
        from apps.orders.models import Order, OrderItem
        can_review = OrderItem.objects.filter(order__user=request.user, product=product).exclude(order__status=Order.STATUS_CANCELLED).exists()

    return render(request, "products/product_detail.html", {
        "product": product,
        "images": product.images.all(),
        "variants": product.variants.filter(is_active=True),
        "similar_products": similar_products,
        "frequently_bought": frequently_bought,
        "recently_viewed": recently_viewed,
        "reviews": reviews,
        "questions": questions,
        "can_review": can_review,
    })


@login_required
def compare_view(request):
    if not request.session.session_key:
        request.session.create()
    if request.user.is_authenticated:
        comp, _ = ProductComparison.objects.get_or_create(user=request.user)
    else:
        comp, _ = ProductComparison.objects.get_or_create(session_key=request.session.session_key, user__isnull=True)
    products = comp.products.select_related("category", "brand").prefetch_related("images", "variants")
    return render(request, "products/compare.html", {"products": products})
