import uuid
from django.contrib.auth.models import AbstractUser
from django.core.validators import RegexValidator
from django.db import models


class User(AbstractUser):
    """Custom user model with email verification and loyalty linkage."""

    email = models.EmailField(unique=True)
    phone = models.CharField(
        max_length=20,
        blank=True,
        validators=[RegexValidator(r"^[0-9+\-\s()]{7,20}$", "Enter a valid phone number.")],
    )
    is_email_verified = models.BooleanField(default=False)
    email_verification_token = models.UUIDField(default=uuid.uuid4, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.email or self.username


class CustomerProfile(models.Model):
    """Extended customer profile, photo, notification & privacy controls."""

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="profile")
    avatar = models.ImageField(upload_to="avatars/", blank=True, null=True)
    bio = models.TextField(blank=True)
    date_of_birth = models.DateField(blank=True, null=True)
    preferred_theme = models.CharField(
        max_length=10,
        choices=[("light", "Light"), ("dark", "Dark")],
        default="light",
    )
    allow_ai_personalization = models.BooleanField(default=True)
    notify_orders = models.BooleanField(default=True)
    notify_promotions = models.BooleanField(default=True)
    notify_price_drops = models.BooleanField(default=True)
    referral_code = models.CharField(max_length=16, unique=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def save(self, *args, **kwargs):
        if not self.referral_code:
            self.referral_code = f"VSK{uuid.uuid4().hex[:7].upper()}"
        super().save(*args, **kwargs)

    def __str__(self):
        return f"Profile({self.user.username})"


class Address(models.Model):
    """Customer shipping and billing address book."""

    LABEL_CHOICES = [
        ("Home", "Home"),
        ("Work", "Work"),
        ("Other", "Other"),
    ]
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="addresses")
    label = models.CharField(max_length=20, choices=LABEL_CHOICES, default="Home")
    full_name = models.CharField(max_length=120)
    phone = models.CharField(max_length=20)
    line1 = models.CharField(max_length=255)
    line2 = models.CharField(max_length=255, blank=True)
    city = models.CharField(max_length=100)
    state = models.CharField(max_length=100)
    postal_code = models.CharField(max_length=20)
    country = models.CharField(max_length=80, default="India")
    is_default = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-is_default", "-updated_at"]
        indexes = [models.Index(fields=["user", "is_default"])]

    def save(self, *args, **kwargs):
        if self.is_default:
            Address.objects.filter(user=self.user, is_default=True).exclude(pk=self.pk).update(is_default=False)
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.full_name} - {self.city}, {self.postal_code}"


class UserPreference(models.Model):
    """Customer shopping preferences feeding AI personalization."""

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="preferences")
    favorite_categories = models.JSONField(default=list, blank=True)
    favorite_brands = models.JSONField(default=list, blank=True)
    preferred_price_min = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    preferred_price_max = models.DecimalField(max_digits=10, decimal_places=2, default=50000)
    preferred_colors = models.JSONField(default=list, blank=True)
    preferred_sizes = models.JSONField(default=list, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Preferences({self.user.username})"


class AuthOTP(models.Model):
    """6-digit OTP verification codes for registration (email + phone) and password reset."""

    PURPOSE_REGISTER = "register"
    PURPOSE_RESET = "password_reset"
    PURPOSE_CHOICES = [
        (PURPOSE_REGISTER, "Registration Verification"),
        (PURPOSE_RESET, "Password Reset"),
    ]

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="otps")
    purpose = models.CharField(max_length=24, choices=PURPOSE_CHOICES)
    email_otp = models.CharField(max_length=6)
    phone_otp = models.CharField(max_length=6, blank=True)
    expires_at = models.DateTimeField()
    attempts = models.PositiveSmallIntegerField(default=0)
    is_used = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["user", "purpose", "is_used"])]

    def __str__(self):
        return f"AuthOTP({self.user.email} - {self.purpose})"
