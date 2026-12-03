from django.shortcuts import render
from apps.support.models import FAQ, SupportConfiguration


def faq_view(request):
    faqs = FAQ.objects.filter(is_active=True)
    return render(request, "support/faq.html", {"faqs": faqs, "support": SupportConfiguration.get_active()})


def about_view(request):
    return render(request, "support/about.html")


def contact_view(request):
    return render(request, "support/contact.html", {"support": SupportConfiguration.get_active()})


def policy_view(request, policy_type):
    cfg = SupportConfiguration.get_active()
    titles = {
        "privacy": "Privacy Policy & AI Data Controls",
        "terms": "Terms & Conditions",
        "returns": "Return & Refund Policy",
    }
    return render(request, "support/policy.html", {
        "policy_type": policy_type,
        "policy_title": titles.get(policy_type, "Store Policy"),
        "support": cfg,
    })
