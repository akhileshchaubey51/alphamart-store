from rest_framework import permissions, status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from apps.support.models import ContactMessage, NewsletterSubscriber, SupportConfiguration


@api_view(["POST"])
@permission_classes([permissions.AllowAny])
def api_newsletter_subscribe(request):
    email = (request.data.get("email") or "").strip().lower()
    if not email or "@" not in email:
        return Response({"detail": "Please provide a valid email address."}, status=status.HTTP_400_BAD_REQUEST)
    sub, created = NewsletterSubscriber.objects.get_or_create(email=email, defaults={"is_active": True})
    if not created and not sub.is_active:
        sub.is_active = True
        sub.save(update_fields=["is_active"])
    return Response(
        {"subscribed": True, "message": "Thank you for subscribing to AlphaMart updates!"},
        status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
    )


@api_view(["POST"])
@permission_classes([permissions.AllowAny])
def api_contact_submit(request):
    data = request.data
    name = (data.get("name") or "").strip()
    email = (data.get("email") or "").strip()
    subject = (data.get("subject") or "").strip()
    message = (data.get("message") or "").strip()
    if not name or not email or not subject or not message:
        return Response({"detail": "All required fields must be filled."}, status=status.HTTP_400_BAD_REQUEST)
    msg = ContactMessage.objects.create(
        name=name,
        email=email,
        subject=subject,
        order_number=(data.get("order_number") or "").strip(),
        message=message,
    )
    return Response({"id": msg.id, "message": "Your message has been received by our support team."}, status=status.HTTP_201_CREATED)


@api_view(["GET"])
@permission_classes([permissions.AllowAny])
def api_support_config(request):
    cfg = SupportConfiguration.get_active()
    return Response({
        "whatsapp_number": cfg.whatsapp_number,
        "whatsapp_greeting": cfg.whatsapp_greeting,
        "support_email": cfg.support_email,
        "support_phone": cfg.support_phone,
        "support_hours": cfg.support_hours,
    })
