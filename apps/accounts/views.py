from django.contrib import messages
from django.contrib.auth import logout
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render

from apps.accounts.models import Address, CustomerProfile, User, UserPreference
from apps.loyalty.models import Referral
from apps.loyalty.services import ensure_loyalty_account, get_active_reward_rule
from apps.notifications.models import Notification
from apps.orders.models import Order
from apps.recommendations.engine import get_recently_viewed


def login_view(request):
    if request.user.is_authenticated:
        return redirect("account_dashboard")
    return render(request, "accounts/login.html")


def register_view(request):
    if request.user.is_authenticated:
        return redirect("account_dashboard")
    return render(request, "accounts/register.html")


def logout_view(request):
    logout(request)
    return redirect("home")


def verify_email_view(request, token):
    user = User.objects.filter(email_verification_token=token).first()
    if user:
        user.is_email_verified = True
        user.save(update_fields=["is_email_verified"])
        messages.success(request, "Your email address has been verified!")
    else:
        messages.error(request, "Invalid or expired verification link.")
    return redirect("account_login")


def password_reset_view(request):
    return render(request, "accounts/password_reset.html")


@login_required
def account_dashboard_view(request):
    profile, _ = CustomerProfile.objects.get_or_create(user=request.user)
    prefs, _ = UserPreference.objects.get_or_create(user=request.user)
    loyalty = ensure_loyalty_account(request.user)
    addresses = Address.objects.filter(user=request.user)
    orders = Order.objects.filter(user=request.user).prefetch_related("items")[:10]
    notifications = Notification.objects.filter(user=request.user)[:15]
    recently_viewed = get_recently_viewed(user=request.user, limit=4)
    return render(request, "accounts/dashboard.html", {
        "profile": profile,
        "prefs": prefs,
        "loyalty": loyalty,
        "addresses": addresses,
        "orders": orders,
        "notifications": notifications,
        "recently_viewed": recently_viewed,
    })


@login_required
def loyalty_dashboard_view(request):
    account = ensure_loyalty_account(request.user)
    profile, _ = CustomerProfile.objects.get_or_create(user=request.user)
    rule = get_active_reward_rule()
    transactions = account.transactions.all()[:30]
    referrals = Referral.objects.filter(referrer=request.user).select_related("referred_user")
    return render(request, "loyalty/loyalty_dashboard.html", {
        "loyalty": account,
        "profile": profile,
        "rule": rule,
        "transactions": transactions,
        "referrals": referrals,
    })
