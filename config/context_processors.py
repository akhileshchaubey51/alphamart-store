from django.conf import settings
from apps.products.models import Category
from apps.support.models import SupportConfiguration
from apps.dashboard.models import AISettings


def store_context(request):
    """Inject global store settings, navigation categories, cart/wishlist counts, and WhatsApp config."""
    support_cfg = SupportConfiguration.get_active()
    ai_cfg = AISettings.get_active()
    nav_categories = Category.objects.filter(is_featured=True, parent__isnull=True).order_by("display_order", "name")[:8]

    cart_count = 0
    wishlist_count = 0
    unread_notifications = 0
    compare_count = 0

    try:
        if request.user.is_authenticated:
            from apps.cart.services import get_or_create_cart
            from apps.wishlist.services import get_or_create_wishlist
            from apps.products.models import ProductComparison
            from apps.notifications.models import Notification

            cart = get_or_create_cart(request)
            cart_count = cart.item_count
            wishlist = get_or_create_wishlist(request)
            wishlist_count = wishlist.item_count
            unread_notifications = Notification.objects.filter(user=request.user, is_read=False).count()
            comp = ProductComparison.objects.filter(user=request.user).first()
            if comp:
                compare_count = comp.products.count()
    except Exception:
        pass

    return {
        "SITE_NAME": settings.SITE_NAME,
        "SITE_TAGLINE": settings.SITE_TAGLINE,
        "SUPPORT_CONFIG": support_cfg,
        "AI_SETTINGS": ai_cfg,
        "NAV_CATEGORIES": nav_categories,
        "CART_COUNT": cart_count,
        "WISHLIST_COUNT": wishlist_count,
        "COMPARE_COUNT": compare_count,
        "UNREAD_NOTIFICATIONS": unread_notifications,
        "WHATSAPP_NUMBER": support_cfg.whatsapp_number or settings.WHATSAPP_BUSINESS_NUMBER,
        "AI_ENABLED": ai_cfg.enable_ai_assistant,
    }
