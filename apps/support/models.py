from django.conf import settings
from django.db import models


class SupportConfiguration(models.Model):
    """Singleton-like admin settings for WhatsApp support & store contact policies."""

    store_name = models.CharField(max_length=120, default="AlphaMart")
    whatsapp_number = models.CharField(max_length=20, default="919389977845")
    whatsapp_greeting = models.CharField(
        max_length=240,
        default="Hello AlphaMart Support! I need assistance with my shopping experience.",
    )
    support_email = models.EmailField(default="chaubeyakhilesh51@gmail.com")
    support_phone = models.CharField(max_length=30, default="+91 93899 77845")
    support_hours = models.CharField(max_length=120, default="Mon–Sat, 9:00 AM – 8:00 PM IST")
    return_policy_summary = models.TextField(
        default="30-day easy returns on unused products in original packaging. Refunds processed within 5 business days."
    )
    shipping_policy_summary = models.TextField(
        default="Free standard delivery on orders above ₹999. Express 1-2 day shipping available nationwide."
    )
    updated_at = models.DateTimeField(auto_now=True)

    @classmethod
    def get_active(cls):
        obj = cls.objects.first()
        if not obj:
            obj = cls.objects.create(
                whatsapp_number=settings.WHATSAPP_BUSINESS_NUMBER,
                support_email=settings.SUPPORT_EMAIL,
            )
        return obj

    def __str__(self):
        return f"SupportConfig({self.whatsapp_number})"


class FAQ(models.Model):
    """Frequently Asked Questions managed in admin dashboard."""

    CATEGORY_CHOICES = [
        ("Orders", "Orders & Tracking"),
        ("Shipping", "Shipping & Delivery"),
        ("Payments", "Payments & Security"),
        ("Returns", "Returns & Refunds"),
        ("AI", "AI Assistant & Privacy"),
        ("Loyalty", "Loyalty & Rewards"),
    ]
    category = models.CharField(max_length=40, choices=CATEGORY_CHOICES, default="Orders")
    question = models.CharField(max_length=255)
    answer = models.TextField()
    display_order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["display_order", "id"]

    def __str__(self):
        return self.question


class NewsletterSubscriber(models.Model):
    """Newsletter email subscriptions."""

    email = models.EmailField(unique=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.email


class ContactMessage(models.Model):
    """Customer contact form submissions."""

    name = models.CharField(max_length=120)
    email = models.EmailField()
    subject = models.CharField(max_length=180)
    order_number = models.CharField(max_length=40, blank=True)
    message = models.TextField()
    is_resolved = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.subject} ({self.email})"
