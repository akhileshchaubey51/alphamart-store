from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.contrib.sitemaps import Sitemap
from django.contrib.sitemaps.views import sitemap
from django.http import HttpResponse
from django.shortcuts import render
from django.urls import include, path, re_path
from django.views.static import serve

from apps.accounts.views import (
    account_dashboard_view,
    login_view,
    logout_view,
    loyalty_dashboard_view,
    password_reset_view,
    register_view,
    verify_email_view,
)
from apps.cart.views import cart_view, checkout_view, shared_wishlist_view, wishlist_view
from apps.dashboard.views import admin_dashboard_view
from apps.orders.views import order_detail_view, order_invoice_view, order_list_view
from apps.products.models import Product
from apps.products.views import compare_view, home_view, product_detail_view, product_list_view
from apps.support.views import about_view, contact_view, faq_view, policy_view


class ProductSitemap(Sitemap):
    changefreq = "daily"
    priority = 0.8

    def items(self):
        return Product.objects.filter(is_active=True)

    def location(self, obj):
        return f"/products/{obj.slug}/"


def robots_txt(request):
    lines = [
        "User-agent: *",
        "Allow: /",
        "Disallow: /admin/",
        "Disallow: /admin-dashboard/",
        "Disallow: /checkout/",
        f"Sitemap: {settings.SITE_URL}/sitemap.xml",
    ]
    return HttpResponse("\n".join(lines), content_type="text/plain")


def custom_404(request, exception=None):
    return render(request, "404.html", status=404)


handler404 = custom_404

urlpatterns = [
    path("django-admin/", admin.site.urls),
    path("api/", include("config.api_urls")),

    # Storefront & Catalog
    path("", home_view, name="home"),
    path("index.html", home_view, name="index_html"),
    path("products/", product_list_view, name="product_list"),
    path("products/<slug:slug>/", product_detail_view, name="product_detail"),
    path("compare/", compare_view, name="compare"),

    # Cart, Wishlist & Checkout
    path("cart/", cart_view, name="cart"),
    path("checkout/", checkout_view, name="checkout"),
    path("wishlist/", wishlist_view, name="wishlist"),
    path("wishlist/shared/<uuid:token>/", shared_wishlist_view, name="shared_wishlist"),

    # Orders & Tracking
    path("orders/", order_list_view, name="order_list"),
    path("orders/<str:order_number>/", order_detail_view, name="order_detail"),
    path("orders/<str:order_number>/invoice/", order_invoice_view, name="order_invoice"),

    # Accounts & Loyalty
    path("account/login/", login_view, name="account_login"),
    path("login.html", login_view, name="login_html"),
    path("account/register/", register_view, name="account_register"),
    path("register.html", register_view, name="register_html"),
    path("account/logout/", logout_view, name="account_logout"),
    path("account/verify/<uuid:token>/", verify_email_view, name="verify_email"),
    path("account/password-reset/", password_reset_view, name="password_reset"),
    path("account/dashboard/", account_dashboard_view, name="account_dashboard"),
    path("dashboard.html", account_dashboard_view, name="dashboard_html"),
    path("account/loyalty/", loyalty_dashboard_view, name="loyalty_dashboard"),

    # Admin Dashboard
    path("admin-dashboard/", admin_dashboard_view, name="admin_dashboard"),
    path("admin-dashboard.html", admin_dashboard_view, name="admin_dashboard_html"),

    # Support & Information Pages
    path("faq/", faq_view, name="faq"),
    path("about/", about_view, name="about"),
    path("contact/", contact_view, name="contact"),
    path("privacy-policy/", policy_view, {"policy_type": "privacy"}, name="privacy_policy"),
    path("terms/", policy_view, {"policy_type": "terms"}, name="terms"),
    path("return-policy/", policy_view, {"policy_type": "returns"}, name="return_policy"),

    # SEO
    path("sitemap.xml", sitemap, {"sitemaps": {"products": ProductSitemap}}, name="django.contrib.sitemaps.views.sitemap"),
    path("robots.txt", robots_txt, name="robots_txt"),
]

# Serve catalog media in both development and Render production
urlpatterns += [
    re_path(r"^media/(?P<path>.*)$", serve, {"document_root": settings.MEDIA_ROOT}),
]
if settings.DEBUG:
    urlpatterns += static(settings.STATIC_URL, document_root=settings.BASE_DIR / "static")
