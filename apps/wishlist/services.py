from apps.wishlist.models import Wishlist


def get_or_create_wishlist(request):
    """Return persistent wishlist for user or session, merging guest items on login."""
    if not request.session.session_key:
        request.session.create()
    session_key = request.session.session_key

    if request.user.is_authenticated:
        user_wl, _ = Wishlist.objects.get_or_create(user=request.user)
        guest_wl = Wishlist.objects.filter(session_key=session_key, user__isnull=True).first()
        if guest_wl and guest_wl.pk != user_wl.pk:
            for item in guest_wl.items.all():
                user_wl.items.get_or_create(product=item.product, defaults={"variant": item.variant})
            guest_wl.delete()
        return user_wl

    wl, _ = Wishlist.objects.get_or_create(session_key=session_key, user__isnull=True)
    return wl
