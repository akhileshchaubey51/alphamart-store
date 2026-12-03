from django.urls import path
from apps.accounts.api import (
    api_addresses,
    api_login,
    api_logout,
    api_password_reset,
    api_password_reset_confirm,
    api_profile,
    api_register,
    api_resend_otp,
    api_verify_registration_otp,
)
from apps.assistant.api import api_assistant_chat, api_assistant_history
from apps.cart.api import (
    api_cart_add,
    api_cart_apply_coupon,
    api_cart_detail,
    api_cart_redeem_points,
    api_cart_remove,
    api_cart_update,
)
from apps.dashboard.api import (
    api_admin_analytics,
    api_admin_create_brand,
    api_admin_create_category,
    api_admin_create_coupon,
    api_admin_delete_product,
    api_admin_save_banner,
    api_admin_save_flash_sale,
    api_admin_save_product,
    api_admin_toggle_product_flags,
    api_admin_update_order_status,
    api_admin_update_settings,
)
from apps.loyalty.api import api_loyalty_detail, api_loyalty_history, api_loyalty_redeem
from apps.notifications.api import (
    api_back_in_stock,
    api_notification_read,
    api_notifications_list,
    api_price_drop_alert,
)
from apps.orders.api import (
    api_order_cancel,
    api_order_create,
    api_order_detail,
    api_order_list,
    api_order_return,
)
from apps.payments.api import api_payment_create, api_payment_verify, api_payment_webhook
from apps.products.api import (
    ProductListAPIView,
    api_category_list,
    api_compare,
    api_product_detail,
    api_product_search,
)
from apps.recommendations.api import (
    api_recommendations_budget,
    api_recommendations_frequently_bought,
    api_recommendations_personalized,
    api_recommendations_recently_viewed,
    api_recommendations_similar,
    api_recommendations_trending,
)
from apps.reviews.api import api_product_question, api_product_reviews, api_review_helpful
from apps.support.api import api_contact_submit, api_newsletter_subscribe, api_support_config
from apps.wishlist.api import (
    api_wishlist_add,
    api_wishlist_detail,
    api_wishlist_move_to_cart,
    api_wishlist_remove,
)

urlpatterns = [
    # Authentication & Account (with OTP Verification & Reset)
    path("auth/register/", api_register, name="api_register"),
    path("auth/verify-otp/", api_verify_registration_otp, name="api_verify_otp"),
    path("auth/resend-otp/", api_resend_otp, name="api_resend_otp"),
    path("auth/login/", api_login, name="api_login"),
    path("auth/logout/", api_logout, name="api_logout"),
    path("auth/password-reset/", api_password_reset, name="api_password_reset"),
    path("auth/password-reset-confirm/", api_password_reset_confirm, name="api_password_reset_confirm"),
    path("auth/profile/", api_profile, name="api_profile"),
    path("auth/addresses/", api_addresses, name="api_addresses"),

    # Products & Categories & Search
    path("products/", ProductListAPIView.as_view(), name="api_products_list"),
    path("products/search/", api_product_search, name="api_products_search"),
    path("products/<str:pk_or_slug>/", api_product_detail, name="api_product_detail"),
    path("categories/", api_category_list, name="api_categories"),
    path("compare/", api_compare, name="api_compare"),

    # Cart
    path("cart/", api_cart_detail, name="api_cart"),
    path("cart/add/", api_cart_add, name="api_cart_add"),
    path("cart/update/", api_cart_update, name="api_cart_update"),
    path("cart/remove/", api_cart_remove, name="api_cart_remove"),
    path("cart/apply-coupon/", api_cart_apply_coupon, name="api_cart_apply_coupon"),
    path("cart/redeem-points/", api_cart_redeem_points, name="api_cart_redeem_points"),

    # Wishlist
    path("wishlist/", api_wishlist_detail, name="api_wishlist"),
    path("wishlist/add/", api_wishlist_add, name="api_wishlist_add"),
    path("wishlist/remove/", api_wishlist_remove, name="api_wishlist_remove"),
    path("wishlist/move-to-cart/", api_wishlist_move_to_cart, name="api_wishlist_move_to_cart"),

    # Orders & Payments
    path("orders/create/", api_order_create, name="api_order_create"),
    path("orders/", api_order_list, name="api_order_list"),
    path("orders/<str:pk_or_number>/", api_order_detail, name="api_order_detail"),
    path("orders/<str:pk_or_number>/cancel/", api_order_cancel, name="api_order_cancel"),
    path("orders/<str:pk_or_number>/return/", api_order_return, name="api_order_return"),

    path("payments/create/", api_payment_create, name="api_payment_create"),
    path("payments/verify/", api_payment_verify, name="api_payment_verify"),
    path("payments/webhook/", api_payment_webhook, name="api_payment_webhook"),

    # AI Recommendations
    path("recommendations/", api_recommendations_personalized, name="api_recommendations"),
    path("recommendations/trending/", api_recommendations_trending, name="api_recommendations_trending"),
    path("recommendations/similar/<int:product_id>/", api_recommendations_similar, name="api_recommendations_similar"),
    path("recommendations/frequently-bought/", api_recommendations_frequently_bought, name="api_recommendations_fbt"),
    path("recommendations/budget/", api_recommendations_budget, name="api_recommendations_budget"),
    path("recommendations/recently-viewed/", api_recommendations_recently_viewed, name="api_recommendations_recent"),

    # AI Shopping Assistant
    path("assistant/chat/", api_assistant_chat, name="api_assistant_chat"),
    path("assistant/history/", api_assistant_history, name="api_assistant_history"),

    # Loyalty
    path("loyalty/", api_loyalty_detail, name="api_loyalty"),
    path("loyalty/history/", api_loyalty_history, name="api_loyalty_history"),
    path("loyalty/redeem/", api_loyalty_redeem, name="api_loyalty_redeem"),

    # Reviews & Q&A
    path("products/<int:pk>/reviews/", api_product_reviews, name="api_product_reviews"),
    path("products/<int:pk>/questions/", api_product_question, name="api_product_question"),
    path("reviews/<int:review_id>/helpful/", api_review_helpful, name="api_review_helpful"),

    # Notifications & Alerts
    path("notifications/", api_notifications_list, name="api_notifications"),
    path("notifications/<int:pk>/read/", api_notification_read, name="api_notification_read"),
    path("alerts/back-in-stock/", api_back_in_stock, name="api_back_in_stock"),
    path("alerts/price-drop/", api_price_drop_alert, name="api_price_drop"),

    # Support & Marketing
    path("newsletter/subscribe/", api_newsletter_subscribe, name="api_newsletter_subscribe"),
    path("contact/", api_contact_submit, name="api_contact_submit"),
    path("support/config/", api_support_config, name="api_support_config"),

    # Admin Dashboard APIs
    path("admin/analytics/", api_admin_analytics, name="api_admin_analytics"),
    path("admin/orders/<int:order_id>/status/", api_admin_update_order_status, name="api_admin_order_status"),
    path("admin/products/save/", api_admin_save_product, name="api_admin_save_product"),
    path("admin/products/<int:pk>/flags/", api_admin_toggle_product_flags, name="api_admin_product_flags"),
    path("admin/products/<int:pk>/delete/", api_admin_delete_product, name="api_admin_delete_product"),
    path("admin/categories/create/", api_admin_create_category, name="api_admin_create_category"),
    path("admin/brands/create/", api_admin_create_brand, name="api_admin_create_brand"),
    path("admin/flash-sales/save/", api_admin_save_flash_sale, name="api_admin_save_flash_sale"),
    path("admin/banners/save/", api_admin_save_banner, name="api_admin_save_banner"),
    path("admin/coupons/create/", api_admin_create_coupon, name="api_admin_create_coupon"),
    path("admin/settings/", api_admin_update_settings, name="api_admin_settings"),
]
