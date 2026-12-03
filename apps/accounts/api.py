import re
import secrets
from datetime import timedelta
from django.conf import settings
from django.contrib.auth import authenticate, login, logout
from django.core.exceptions import ValidationError
from django.core.mail import send_mail
from django.core.validators import validate_email
from django.utils import timezone
from rest_framework import permissions, status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from apps.accounts.models import Address, AuthOTP, CustomerProfile, User, UserPreference
from apps.cart.services import get_or_create_cart
from apps.loyalty.services import ensure_loyalty_account, process_referral
from apps.wishlist.services import get_or_create_wishlist


def _normalize_phone_10(raw_phone: str) -> str:
    digits = re.sub(r"\D", "", raw_phone or "")
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    return digits


def _validate_strict_email(email: str) -> tuple[bool, str]:
    cleaned = (email or "").strip().lower()
    if not cleaned or "@" not in cleaned:
        return False, "Please enter a valid email address containing '@'."
    try:
        validate_email(cleaned)
    except ValidationError:
        return False, "Please enter a valid email address (e.g. name@example.com)."
    return True, cleaned


def _validate_strong_password(password: str) -> tuple[bool, str]:
    if len(password or "") < 8:
        return False, "Password must be at least 8 characters long."
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        return False, "Password must include at least one letter and one number."
    return True, ""


def _issue_otp(user: User, purpose: str) -> AuthOTP:
    AuthOTP.objects.filter(user=user, purpose=purpose, is_used=False).update(is_used=True)
    code = f"{secrets.randbelow(900000) + 100000}"
    otp_obj = AuthOTP.objects.create(
        user=user,
        purpose=purpose,
        email_otp=code,
        phone_otp=code,
        expires_at=timezone.now() + timedelta(minutes=10),
    )
    subject_label = "Email & Account Verification OTP" if purpose == AuthOTP.PURPOSE_REGISTER else "Password Reset OTP"
    send_mail(
        subject=f"{settings.SITE_NAME} — {subject_label}",
        message=(
            f"Hello {user.first_name or user.username},\n\n"
            f"Your 6-digit OTP code is: {code}\n"
            f"This OTP is valid for 10 minutes. Do not share it with anyone.\n\n"
            f"Registered Phone: {user.phone}"
        ),
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[user.email],
        fail_silently=False,
    )
    return otp_obj


def _user_payload(user: User) -> dict:
    profile, _ = CustomerProfile.objects.get_or_create(user=user)
    loyalty = ensure_loyalty_account(user)
    return {
        "id": user.id,
        "username": user.username,
        "email": user.email,
        "first_name": user.first_name,
        "last_name": user.last_name,
        "phone": user.phone,
        "is_staff": user.is_staff,
        "is_email_verified": user.is_email_verified,
        "referral_code": profile.referral_code,
        "allow_ai_personalization": profile.allow_ai_personalization,
        "preferred_theme": profile.preferred_theme,
        "loyalty_points": loyalty.points_balance,
        "loyalty_tier": loyalty.tier,
    }


@api_view(["POST"])
@permission_classes([permissions.AllowAny])
def api_register(request):
    data = request.data
    ok_email, email_or_err = _validate_strict_email(data.get("email"))
    if not ok_email:
        return Response({"detail": email_or_err}, status=status.HTTP_400_BAD_REQUEST)
    email = email_or_err

    phone = _normalize_phone_10(data.get("phone"))
    if not re.fullmatch(r"\d{10}", phone):
        return Response(
            {"detail": "Phone number must be exactly 10 digits (e.g. 9876543210)."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    password = data.get("password") or ""
    ok_pw, pw_err = _validate_strong_password(password)
    if not ok_pw:
        return Response({"detail": pw_err}, status=status.HTTP_400_BAD_REQUEST)

    first_name = (data.get("first_name") or "").strip()
    if len(first_name) < 2:
        return Response({"detail": "Please enter your full first name."}, status=status.HTTP_400_BAD_REQUEST)

    last_name = (data.get("last_name") or "").strip()
    referral_code = (data.get("referral_code") or "").strip()

    if User.objects.filter(email=email).exists():
        return Response({"detail": "An account with this email already exists."}, status=status.HTTP_400_BAD_REQUEST)
    if User.objects.filter(phone=phone).exists():
        return Response({"detail": "An account with this 10-digit phone number already exists."}, status=status.HTTP_400_BAD_REQUEST)

    base_username = re.sub(r"[^a-z0-9_]", "", (data.get("username") or email.split("@")[0]).lower()) or "customer"
    cand = base_username
    n = 1
    while User.objects.filter(username=cand).exists():
        cand = f"{base_username}{n}"
        n += 1

    user = User.objects.create_user(
        username=cand,
        email=email,
        password=password,
        first_name=first_name,
        last_name=last_name,
        phone=phone,
        is_email_verified=True,
    )

    CustomerProfile.objects.get_or_create(user=user)
    UserPreference.objects.get_or_create(user=user)
    ensure_loyalty_account(user)
    if referral_code:
        process_referral(user, referral_code)

    login(request, user)
    get_or_create_cart(request)
    get_or_create_wishlist(request)
    return Response(
        {
            "user": _user_payload(user),
            "email": user.email,
            "phone": user.phone,
            "message": "Account created and signed in! Welcome aboard.",
        },
        status=status.HTTP_201_CREATED,
    )


@api_view(["POST"])
@permission_classes([permissions.AllowAny])
def api_verify_registration_otp(request):
    ok_email, email_or_err = _validate_strict_email(request.data.get("email"))
    if not ok_email:
        return Response({"detail": email_or_err}, status=status.HTTP_400_BAD_REQUEST)
    email = email_or_err
    otp_code = (request.data.get("otp") or "").strip()
    if not re.fullmatch(r"\d{6}", otp_code):
        return Response({"detail": "Please enter a valid 6-digit OTP code."}, status=status.HTTP_400_BAD_REQUEST)

    user = User.objects.filter(email=email).first()
    if not user:
        return Response({"detail": "Account not found."}, status=status.HTTP_404_NOT_FOUND)

    otp_rec = AuthOTP.objects.filter(user=user, purpose=AuthOTP.PURPOSE_REGISTER, is_used=False).first()
    if not otp_rec:
        return Response({"detail": "No active OTP found. Please request a new OTP."}, status=status.HTTP_400_BAD_REQUEST)
    if timezone.now() > otp_rec.expires_at:
        return Response({"detail": "OTP has expired. Please request a new OTP."}, status=status.HTTP_400_BAD_REQUEST)
    if otp_rec.attempts >= 5:
        return Response({"detail": "Too many invalid OTP attempts. Please resend a new OTP."}, status=status.HTTP_429_TOO_MANY_REQUESTS)

    if otp_rec.email_otp != otp_code:
        otp_rec.attempts += 1
        otp_rec.save(update_fields=["attempts"])
        return Response({"detail": "Incorrect OTP code."}, status=status.HTTP_400_BAD_REQUEST)

    otp_rec.is_used = True
    otp_rec.save(update_fields=["is_used"])
    user.is_email_verified = True
    user.save(update_fields=["is_email_verified"])

    ensure_loyalty_account(user)
    pending_ref = request.session.pop(f"pending_ref_{user.id}", "") or (request.data.get("referral_code") or "").strip()
    if pending_ref:
        process_referral(user, pending_ref)

    login(request, user)
    get_or_create_cart(request)
    get_or_create_wishlist(request)
    return Response({"verified": True, "user": _user_payload(user), "message": "Email & phone verified! Welcome aboard."})


@api_view(["POST"])
@permission_classes([permissions.AllowAny])
def api_resend_otp(request):
    ok_email, email_or_err = _validate_strict_email(request.data.get("email"))
    if not ok_email:
        return Response({"detail": email_or_err}, status=status.HTTP_400_BAD_REQUEST)
    purpose = request.data.get("purpose") or AuthOTP.PURPOSE_REGISTER
    if purpose not in (AuthOTP.PURPOSE_REGISTER, AuthOTP.PURPOSE_RESET):
        purpose = AuthOTP.PURPOSE_REGISTER

    user = User.objects.filter(email=email_or_err).first()
    if user:
        _issue_otp(user, purpose)
    return Response({"message": "If the email is registered, a fresh 6-digit OTP has been sent."})


@api_view(["POST"])
@permission_classes([permissions.AllowAny])
def api_login(request):
    identifier = (request.data.get("email") or request.data.get("username") or "").strip()
    password = request.data.get("password") or ""
    if not identifier or not password:
        return Response({"detail": "Email and password are required."}, status=status.HTTP_400_BAD_REQUEST)

    if "@" not in identifier and not User.objects.filter(username__iexact=identifier, is_staff=True).exists():
        return Response({"detail": "Please sign in with a valid email address containing '@'."}, status=status.HTTP_400_BAD_REQUEST)

    user_obj = User.objects.filter(email__iexact=identifier).first() or User.objects.filter(username__iexact=identifier).first()
    user = authenticate(request, username=user_obj.username if user_obj else identifier, password=password)
    if not user:
        return Response({"detail": "Invalid email or password."}, status=status.HTTP_401_UNAUTHORIZED)

    if not user.is_email_verified:
        user.is_email_verified = True
        user.save(update_fields=["is_email_verified"])

    login(request, user)
    get_or_create_cart(request)
    get_or_create_wishlist(request)
    return Response({"user": _user_payload(user), "message": "Logged in successfully."})


@api_view(["POST"])
@permission_classes([permissions.AllowAny])
def api_logout(request):
    logout(request)
    return Response({"message": "Logged out successfully."})


def _perform_password_reset(request):
    ok_email, email_or_err = _validate_strict_email(request.data.get("email"))
    if not ok_email:
        return Response({"detail": email_or_err}, status=status.HTTP_400_BAD_REQUEST)

    phone = _normalize_phone_10(request.data.get("phone"))
    if not re.fullmatch(r"\d{10}", phone):
        return Response({"detail": "Registered 10-digit mobile number is required."}, status=status.HTTP_400_BAD_REQUEST)

    new_password = request.data.get("new_password") or ""
    ok_pw, pw_err = _validate_strong_password(new_password)
    if not ok_pw:
        return Response({"detail": pw_err}, status=status.HTTP_400_BAD_REQUEST)

    user = User.objects.filter(email__iexact=email_or_err, phone=phone).first()
    if not user:
        return Response({"detail": "No account matched that email and 10-digit mobile number."}, status=status.HTTP_400_BAD_REQUEST)

    user.set_password(new_password)
    user.is_email_verified = True
    user.save(update_fields=["password", "is_email_verified"])
    return Response({"reset": True, "message": "Password updated successfully! You can now sign in."})


@api_view(["POST"])
@permission_classes([permissions.AllowAny])
def api_password_reset(request):
    return _perform_password_reset(request)


@api_view(["POST"])
@permission_classes([permissions.AllowAny])
def api_password_reset_confirm(request):
    return _perform_password_reset(request)


@api_view(["GET", "PATCH"])
@permission_classes([permissions.IsAuthenticated])
def api_profile(request):
    user = request.user
    profile, _ = CustomerProfile.objects.get_or_create(user=user)
    if request.method == "PATCH":
        if "phone" in request.data:
            phone = _normalize_phone_10(request.data["phone"])
            if not re.fullmatch(r"\d{10}", phone):
                return Response({"detail": "Phone must be exactly 10 digits."}, status=status.HTTP_400_BAD_REQUEST)
            user.phone = phone
        user.first_name = request.data.get("first_name", user.first_name)
        user.last_name = request.data.get("last_name", user.last_name)
        user.save(update_fields=["first_name", "last_name", "phone", "updated_at"])
        for field in ("bio", "preferred_theme", "allow_ai_personalization", "notify_orders", "notify_promotions", "notify_price_drops"):
            if field in request.data:
                setattr(profile, field, request.data[field])
        profile.save()
    return Response({"user": _user_payload(user)})


@api_view(["GET", "POST"])
@permission_classes([permissions.IsAuthenticated])
def api_addresses(request):
    if request.method == "GET":
        addrs = list(
            Address.objects.filter(user=request.user).values(
                "id", "label", "full_name", "phone", "line1", "line2", "city", "state", "postal_code", "country", "is_default"
            )
        )
        return Response({"addresses": addrs})

    data = request.data
    required = ["full_name", "phone", "line1", "city", "state", "postal_code"]
    for f in required:
        if not (data.get(f) or "").strip():
            return Response({"detail": f"{f.replace('_', ' ').title()} is required."}, status=status.HTTP_400_BAD_REQUEST)

    addr = Address.objects.create(
        user=request.user,
        label=data.get("label", "Home"),
        full_name=data["full_name"].strip(),
        phone=_normalize_phone_10(data["phone"]) or data["phone"].strip(),
        line1=data["line1"].strip(),
        line2=(data.get("line2") or "").strip(),
        city=data["city"].strip(),
        state=data["state"].strip(),
        postal_code=data["postal_code"].strip(),
        country=(data.get("country") or "India").strip(),
        is_default=bool(data.get("is_default", False)),
    )
    return Response({"address": {"id": addr.id, "full_name": addr.full_name, "city": addr.city}}, status=status.HTTP_201_CREATED)
