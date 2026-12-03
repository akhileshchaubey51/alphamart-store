"""AI Shopping Assistant grounded strictly in live database inventory, pricing, and policies."""

import re
from decimal import Decimal
import requests
from django.conf import settings
from django.db.models import Q

from apps.dashboard.models import AISettings
from apps.orders.models import Order
from apps.products.models import Category, Product
from apps.recommendations.engine import get_budget_recommendations, get_similar_products, get_trending_products
from apps.support.models import SupportConfiguration


def _serialize_chat_product(p: Product) -> dict:
    return {
        "id": p.id,
        "slug": p.slug,
        "title": p.title,
        "brand": p.brand.name,
        "category": p.category.name,
        "price": str(p.discounted_price),
        "original_price": str(p.original_price),
        "discount_percentage": p.discount_percentage,
        "rating": str(p.average_rating),
        "in_stock": p.in_stock,
        "stock": p.total_stock,
        "image_url": p.primary_image_url,
        "url": f"/products/{p.slug}/",
    }


def _extract_budget(message: str):
    cleaned = message.replace(",", "")
    m = re.search(r"(?:under|below|within|budget(?:\s+of)?|max|less\s+than|₹|rs\.?|inr)\s*₹?\s*(\d{3,6})", cleaned, re.I)
    if m:
        return Decimal(m.group(1))
    return None


def _search_catalog_for_message(message: str, limit: int = 4):
    lower = message.lower()
    budget = _extract_budget(message)

    # Check category match
    matched_cat = None
    for cat in Category.objects.all():
        words = [w for w in re.split(r"[\s\-&]+", cat.name.lower()) if len(w) > 2]
        if cat.name.lower() in lower or any(w in lower for w in words):
            matched_cat = cat
            break

    if budget is not None:
        return get_budget_recommendations(
            max_budget=budget,
            category_slug=matched_cat.slug if matched_cat else "",
            limit=limit,
        ), budget, matched_cat

    if "best" in lower and ("rated" in lower or "rating" in lower or "top" in lower):
        qs = Product.objects.filter(is_active=True).select_related("category", "brand").prefetch_related("images")
        if matched_cat:
            qs = qs.filter(category=matched_cat)
        return list(qs.order_by("-average_rating", "-purchase_count")[:limit]), None, matched_cat

    # Token search over title, brand, category, tags, description
    stop = {"suggest", "find", "show", "me", "a", "an", "the", "best", "good", "products", "product", "please", "compare", "with", "and", "or", "for", "in", "of", "under", "about", "specs", "specifications", "explain", "similar", "to"}
    tokens = [t for t in re.findall(r"[a-z0-9]+", lower) if len(t) > 2 and t not in stop]

    qs = Product.objects.filter(is_active=True).select_related("category", "brand").prefetch_related("images")
    if matched_cat:
        qs = qs.filter(category=matched_cat)

    if tokens:
        q = Q()
        for t in tokens[:6]:
            q |= Q(title__icontains=t) | Q(brand__name__icontains=t) | Q(description__icontains=t) | Q(category__name__icontains=t)
        found = list(qs.filter(q).distinct().order_by("-average_rating", "-purchase_count")[:limit])
        if found:
            return found, None, matched_cat

    if matched_cat:
        return list(qs.order_by("-average_rating")[:limit]), None, matched_cat
    return get_trending_products(limit=limit), None, None


def _build_grounded_fallback_reply(message: str, user) -> tuple[str, list[dict]]:
    lower = message.lower()
    support_cfg = SupportConfiguration.get_active()

    # 1. Order status intent (requires authentication)
    if "order" in lower and any(w in lower for w in ("status", "track", "where", "my order", "delivery")):
        if not user or not user.is_authenticated:
            return (
                "To protect your privacy, please sign in to your account first so I can securely check your order status. You can log in at /account/login/.",
                [],
            )
        order_match = re.search(r"VSK-[A-Z0-9]{6,10}", message, re.I)
        if order_match:
            order = Order.objects.filter(user=user, order_number__iexact=order_match.group(0)).first()
        else:
            order = Order.objects.filter(user=user).order_by("-created_at").first()
        if not order:
            return ("I checked your account and couldn't find any orders matching that request yet.", [])
        eta = order.shipment.estimated_delivery.strftime("%d %b %Y") if hasattr(order, "shipment") and order.shipment.estimated_delivery else "2-4 business days"
        return (
            f"Your order **{order.order_number}** is currently **{order.status}** (Payment: {order.payment_status}). "
            f"Total: ₹{order.total_amount}. Estimated delivery: {eta}. You can view the full tracking timeline at /orders/{order.order_number}/.",
            [],
        )

    # 2. Shipping & return policy intent
    if any(w in lower for w in ("shipping", "delivery", "return", "refund", "warranty")):
        return (
            f"**Shipping:** {support_cfg.shipping_policy_summary}\n\n"
            f"**Returns & Refunds:** {support_cfg.return_policy_summary}\n\n"
            f"Need personal help? Reach us on WhatsApp or at {support_cfg.support_email}.",
            [],
        )

    # 3. Compare two products
    if "compare" in lower:
        products, _, _ = _search_catalog_for_message(message, limit=2)
        if len(products) >= 2:
            a, b = products[0], products[1]
            reply = (
                f"Here is a live catalog comparison between **{a.title}** and **{b.title}**:\n"
                f"• **{a.title}** ({a.brand.name}): ₹{a.discounted_price} | Rating: {a.average_rating}★ | Stock: {a.total_stock} units\n"
                f"• **{b.title}** ({b.brand.name}): ₹{b.discounted_price} | Rating: {b.average_rating}★ | Stock: {b.total_stock} units\n\n"
                f"Click either product card below or add both to our Side-by-Side Compare Tool at /compare/."
            )
            return reply, [_serialize_chat_product(a), _serialize_chat_product(b)]

    # 4. Similar products
    if "similar" in lower:
        products, _, _ = _search_catalog_for_message(message, limit=1)
        if products:
            sims = get_similar_products(products[0], limit=3)
            if sims:
                return (
                    f"Based on **{products[0].title}**, here are the closest matches from our catalog:",
                    [_serialize_chat_product(p) for p in sims],
                )

    # 5. General product discovery / budget / specs
    products, budget, matched_cat = _search_catalog_for_message(message, limit=4)
    if not products:
        return (
            "I couldn't find an exact in-stock match for that query right now. Try browsing our full catalog at /products/ or raising your budget filter.",
            [],
        )

    if budget is not None:
        intro = f"Here are the best verified products under **₹{budget:,.0f}**"
        if matched_cat:
            intro += f" in **{matched_cat.name}**"
        intro += ":"
    elif matched_cat:
        intro = f"Top picks from **{matched_cat.name}** currently in stock:"
    else:
        intro = "Here are top-rated products matching your request:"

    return intro, [_serialize_chat_product(p) for p in products]


def _call_external_ai_api(message: str, products_context: list[dict], support_cfg, order_context: str = "") -> tuple[str, str]:
    """Call configured Gemini or OpenAI-compatible AI API using server-side AI_API_KEY."""
    api_key = settings.AI_API_KEY
    ai_cfg = AISettings.get_active()
    model = ai_cfg.ai_model_name or settings.AI_MODEL
    provider = (ai_cfg.ai_provider or settings.AI_PROVIDER).lower()

    system_instruction = (
        f"{ai_cfg.assistant_persona}. Answer concisely in 2-4 sentences. "
        "CRITICAL RULE: Only state product names, prices (in ₹), ratings, and stock quantities from the provided VERIFIED_CATALOG JSON. "
        "Never invent products, prices, or order details.\n"
        f"Shipping policy: {support_cfg.shipping_policy_summary}\n"
        f"Return policy: {support_cfg.return_policy_summary}\n"
        f"VERIFIED_CATALOG: {products_context}\n"
        f"{order_context}"
    )

    if provider == "gemini":
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
        payload = {
            "contents": [{"role": "user", "parts": [{"text": f"{system_instruction}\n\nCustomer question: {message}"}]}],
            "generationConfig": {"temperature": 0.3, "maxOutputTokens": 320},
        }
        resp = requests.post(url, json=payload, timeout=15)
        resp.raise_for_status()
        data = resp.json()
        text = data["candidates"][0]["content"]["parts"][0]["text"].strip()
        return text, f"gemini:{model}"

    # OpenAI-compatible chat completions fallback
    resp = requests.post(
        "https://api.openai.com/v1/chat/completions",
        headers={"Authorization": f"Bearer {api_key}"},
        json={
            "model": model,
            "messages": [
                {"role": "system", "content": system_instruction},
                {"role": "user", "content": message},
            ],
            "temperature": 0.3,
            "max_tokens": 320,
        },
        timeout=15,
    )
    resp.raise_for_status()
    text = resp.json()["choices"][0]["message"]["content"].strip()
    return text, f"openai:{model}"


def handle_assistant_query(message: str, user=None) -> dict:
    """Process a customer query via live AI API (if configured) with guaranteed DB-grounded fallback."""
    ai_cfg = AISettings.get_active()
    if not ai_cfg.enable_ai_assistant:
        return {
            "reply": "Our AI Shopping Assistant is currently paused by the store administrator. Please contact us via WhatsApp support!",
            "products": [],
            "provider_used": "disabled",
        }

    fallback_reply, product_cards = _build_grounded_fallback_reply(message, user)

    # If AI_API_KEY is configured and query isn't unauthenticated order-status block, enhance phrasing via live LLM
    if settings.AI_API_KEY and not ("sign in to your account" in fallback_reply.lower()):
        try:
            support_cfg = SupportConfiguration.get_active()
            order_ctx = ""
            if user and user.is_authenticated and "order" in message.lower():
                recent = Order.objects.filter(user=user).order_by("-created_at").first()
                if recent:
                    order_ctx = f"USER_LATEST_ORDER: {recent.order_number}, status={recent.status}, total=INR {recent.total_amount}."
            ai_text, provider = _call_external_ai_api(message, product_cards, support_cfg, order_ctx)
            return {
                "reply": ai_text,
                "products": product_cards,
                "provider_used": provider,
            }
        except Exception:
            pass

    return {
        "reply": fallback_reply,
        "products": product_cards,
        "provider_used": "grounded-db-engine",
    }
