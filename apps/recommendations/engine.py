"""Python AI Recommendation Engine combining Content-Based TF-IDF + Collaborative Co-occurrence."""

from collections import Counter, defaultdict
from decimal import Decimal
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from django.db.models import Count, Q
from apps.dashboard.models import AISettings
from apps.orders.models import OrderItem
from apps.products.models import Product
from apps.recommendations.models import ProductRecommendation, UserProductInteraction


def _product_corpus_text(product: Product) -> str:
    tags = " ".join(product.tags or [])
    price_band = (
        "budget"
        if product.discounted_price < Decimal("2000")
        else "midrange"
        if product.discounted_price < Decimal("15000")
        else "premium"
    )
    return (
        f"{product.title} {product.category.name} {product.brand.name} "
        f"{tags} {product.short_description} {product.description} {price_band}"
    )


def _compute_content_similarity_matrix(products):
    if len(products) < 2:
        return None
    texts = [_product_corpus_text(p) for p in products]
    vectorizer = TfidfVectorizer(stop_words="english", max_features=600)
    tfidf = vectorizer.fit_transform(texts)
    sim = cosine_similarity(tfidf)

    # Blend normalized price proximity (20% weight) so similar price tiers rank higher
    prices = np.array([float(p.discounted_price) for p in products], dtype=float)
    max_p = max(prices.max(), 1.0)
    price_diff = np.abs(prices[:, None] - prices[None, :]) / max_p
    price_sim = 1.0 - np.clip(price_diff, 0.0, 1.0)
    return 0.80 * sim + 0.20 * price_sim


def get_similar_products(product: Product, limit: int = 6):
    """Content-based TF-IDF + price-tier similarity over active catalog products."""
    ai_cfg = AISettings.get_active()
    if not ai_cfg.enable_recommendations:
        return list(
            Product.objects.filter(is_active=True, category=product.category)
            .exclude(pk=product.pk)
            .select_related("category", "brand")
            .prefetch_related("images")[:limit]
        )

    products = list(
        Product.objects.filter(is_active=True)
        .select_related("category", "brand")
        .prefetch_related("images")
    )
    if len(products) <= 1:
        return []

    id_to_idx = {p.id: i for i, p in enumerate(products)}
    if product.id not in id_to_idx:
        return []

    matrix = _compute_content_similarity_matrix(products)
    idx = id_to_idx[product.id]
    scores = matrix[idx]
    ranked_indices = np.argsort(-scores)

    results = []
    for r_idx in ranked_indices:
        cand = products[r_idx]
        if cand.id == product.id:
            continue
        results.append(cand)
        if len(results) >= limit:
            break
    return results


def get_frequently_bought_together(product: Product = None, limit: int = 4):
    """Collaborative co-occurrence from historical orders + cart/purchase interactions."""
    if product:
        order_ids = list(
            OrderItem.objects.filter(product=product).values_list("order_id", flat=True)[:200]
        )
        co_counts = Counter()
        if order_ids:
            for pid in OrderItem.objects.filter(order_id__in=order_ids).exclude(product=product).values_list(
                "product_id", flat=True
            ):
                if pid:
                    co_counts[pid] += 3

        # Also augment with session/user cart+purchase interaction co-occurrence
        interacted_users = UserProductInteraction.objects.filter(
            product=product, action__in=["cart", "purchase"]
        ).values_list("user_id", flat=True)
        for pid in (
            UserProductInteraction.objects.filter(
                user_id__in=[u for u in interacted_users if u], action__in=["cart", "purchase"]
            )
            .exclude(product=product)
            .values_list("product_id", flat=True)[:200]
        ):
            co_counts[pid] += 1

        if co_counts:
            top_ids = [pid for pid, _ in co_counts.most_common(limit)]
            prod_map = {
                p.id: p
                for p in Product.objects.filter(id__in=top_ids, is_active=True)
                .select_related("category", "brand")
                .prefetch_related("images")
            }
            ordered = [prod_map[pid] for pid in top_ids if pid in prod_map]
            if len(ordered) >= limit:
                return ordered[:limit]

        # Backfill from complementary / similar items
        similar = get_similar_products(product, limit=limit + 2)
        seen = {product.id}
        out = []
        for p in similar:
            if p.id not in seen:
                out.append(p)
                seen.add(p.id)
            if len(out) >= limit:
                break
        return out

    # Global bundle pairs when no specific product is passed
    pairs = Counter()
    order_products = defaultdict(list)
    for oid, pid in OrderItem.objects.values_list("order_id", "product_id")[:500]:
        if pid:
            order_products[oid].append(pid)
    for oid, pids in order_products.items():
        unique = sorted(set(pids))
        for i in range(len(unique)):
            for j in range(i + 1, len(unique)):
                pairs[(unique[i], unique[j])] += 1

    if pairs:
        top_pids = []
        for (a, b), _ in pairs.most_common(limit):
            top_pids.extend([a, b])
        seen = set()
        dedup_ids = [x for x in top_pids if not (x in seen or seen.add(x))][:limit]
        return list(
            Product.objects.filter(id__in=dedup_ids, is_active=True)
            .select_related("category", "brand")
            .prefetch_related("images")
        )
    return get_trending_products(limit=limit)


def get_trending_products(limit: int = 8):
    """Rank products by weighted purchase count, views, and ratings."""
    products = list(
        Product.objects.filter(is_active=True)
        .select_related("category", "brand")
        .prefetch_related("images")
    )
    products.sort(
        key=lambda p: (
            (p.purchase_count * 4.0)
            + (p.view_count * 0.4)
            + (float(p.average_rating) * 12.0)
            + (15.0 if p.is_trending else 0.0)
        ),
        reverse=True,
    )
    return products[:limit]


def get_budget_recommendations(max_budget: Decimal, min_budget: Decimal = Decimal("0"), category_slug: str = "", limit: int = 8):
    """Find best-rated, highest-value products strictly within customer budget."""
    qs = Product.objects.filter(
        is_active=True,
        discounted_price__lte=max_budget,
        discounted_price__gte=min_budget,
    ).select_related("category", "brand").prefetch_related("images")
    if category_slug:
        qs = qs.filter(category__slug=category_slug)
    items = list(qs)
    items.sort(
        key=lambda p: (
            float(p.average_rating) * 15.0
            + p.discount_percentage * 0.8
            + p.purchase_count * 1.5
        ),
        reverse=True,
    )
    return items[:limit]


def get_personalized_recommendations(user=None, session_key: str = "", limit: int = 8):
    """Hybrid Content + Collaborative recommendations respecting user privacy setting."""
    ai_cfg = AISettings.get_active()
    if not ai_cfg.enable_recommendations:
        return get_trending_products(limit=limit)

    allow_personalization = True
    fav_categories = []
    fav_brands = []
    if user and user.is_authenticated:
        profile = getattr(user, "profile", None)
        if profile and not profile.allow_ai_personalization:
            allow_personalization = False
        pref = getattr(user, "preferences", None)
        if pref:
            fav_categories = pref.favorite_categories or []
            fav_brands = pref.favorite_brands or []

    if not allow_personalization:
        return get_trending_products(limit=limit)

    # Gather recent interactions
    interaction_q = Q()
    if user and user.is_authenticated:
        interaction_q |= Q(user=user)
    if session_key:
        interaction_q |= Q(session_key=session_key)

    recent_interactions = []
    if interaction_q:
        recent_interactions = list(
            UserProductInteraction.objects.filter(interaction_q)
            .select_related("product", "product__category", "product__brand")
            .order_by("-created_at")[:25]
        )

    # Cold-start: new customer without interaction history -> preferences or trending/best sellers
    if not recent_interactions and not fav_categories and not fav_brands:
        return get_trending_products(limit=limit)

    all_products = list(
        Product.objects.filter(is_active=True)
        .select_related("category", "brand")
        .prefetch_related("images")
    )
    if not all_products:
        return []

    id_to_idx = {p.id: i for i, p in enumerate(all_products)}
    matrix = _compute_content_similarity_matrix(all_products)
    score_vec = np.zeros(len(all_products), dtype=float)

    purchased_ids = set()
    interacted_weights = defaultdict(float)
    for inter in recent_interactions:
        if inter.action == UserProductInteraction.ACTION_PURCHASE:
            purchased_ids.add(inter.product_id)
        interacted_weights[inter.product_id] += inter.weight

    if matrix is not None:
        for pid, w in interacted_weights.items():
            if pid in id_to_idx:
                score_vec += matrix[id_to_idx[pid]] * w

    # Boost declared preferences & collaborative signals
    for i, p in enumerate(all_products):
        if p.category.slug in fav_categories or p.category.name in fav_categories:
            score_vec[i] += 1.8
        if p.brand.slug in fav_brands or p.brand.name in fav_brands:
            score_vec[i] += 1.2
        score_vec[i] += float(p.average_rating) * 0.15 + min(p.purchase_count * 0.05, 1.5)
        if p.id in purchased_ids:
            score_vec[i] *= 0.35  # Downrank already purchased items

    ranked = np.argsort(-score_vec)
    results = [all_products[idx] for idx in ranked[:limit]]

    # Record recommendation event for admin AI analytics
    if user and user.is_authenticated and results:
        top = results[0]
        ProductRecommendation.objects.create(
            user=user,
            recommended_product=top,
            algorithm="hybrid",
            score=float(score_vec[id_to_idx[top.id]]),
        )
    return results


def get_recently_viewed(user=None, session_key: str = "", limit: int = 6):
    q = Q(action=UserProductInteraction.ACTION_VIEW)
    if user and user.is_authenticated:
        q &= Q(user=user)
    elif session_key:
        q &= Q(session_key=session_key)
    else:
        return []

    seen = set()
    ordered_ids = []
    for pid in UserProductInteraction.objects.filter(q).order_by("-created_at").values_list("product_id", flat=True)[:40]:
        if pid not in seen:
            seen.add(pid)
            ordered_ids.append(pid)
        if len(ordered_ids) >= limit:
            break
    if not ordered_ids:
        return []
    pmap = {
        p.id: p
        for p in Product.objects.filter(id__in=ordered_ids, is_active=True)
        .select_related("category", "brand")
        .prefetch_related("images")
    }
    return [pmap[pid] for pid in ordered_ids if pid in pmap]
