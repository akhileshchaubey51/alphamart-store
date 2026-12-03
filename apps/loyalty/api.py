from rest_framework import permissions, status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from apps.accounts.models import CustomerProfile
from apps.cart.services import get_or_create_cart
from apps.loyalty.models import LoyaltyTransaction, Referral
from apps.loyalty.services import ensure_loyalty_account, get_active_reward_rule


@api_view(["GET"])
@permission_classes([permissions.IsAuthenticated])
def api_loyalty_detail(request):
    account = ensure_loyalty_account(request.user)
    rule = get_active_reward_rule()
    profile, _ = CustomerProfile.objects.get_or_create(user=request.user)
    referrals_count = Referral.objects.filter(referrer=request.user).count()
    return Response({
        "points_balance": account.points_balance,
        "lifetime_points": account.lifetime_points,
        "tier": account.tier,
        "tier_discount_percent": account.tier_discount_percent,
        "referral_code": profile.referral_code,
        "referrals_count": referrals_count,
        "rule": {
            "points_per_100_inr": rule.points_per_100_inr,
            "point_value_inr": str(rule.point_value_inr),
            "min_redeem_points": rule.min_redeem_points,
            "max_redeem_percent": rule.max_redeem_percent,
            "referral_referrer_points": rule.referral_referrer_points,
        },
    })


@api_view(["GET"])
@permission_classes([permissions.IsAuthenticated])
def api_loyalty_history(request):
    account = ensure_loyalty_account(request.user)
    txs = [
        {
            "id": tx.id,
            "tx_type": tx.tx_type,
            "tx_label": tx.get_tx_type_display(),
            "points": tx.points,
            "description": tx.description,
            "reference_id": tx.reference_id,
            "created_at": tx.created_at.isoformat(),
        }
        for tx in account.transactions.all()[:50]
    ]
    return Response({"transactions": txs})


@api_view(["POST"])
@permission_classes([permissions.IsAuthenticated])
def api_loyalty_redeem(request):
    """Apply loyalty points discount to active shopping cart (validated at checkout)."""
    account = ensure_loyalty_account(request.user)
    rule = get_active_reward_rule()
    try:
        points = int(request.data.get("points", 0))
    except (TypeError, ValueError):
        return Response({"detail": "Invalid points value."}, status=status.HTTP_400_BAD_REQUEST)

    if points < rule.min_redeem_points:
        return Response({"detail": f"Minimum {rule.min_redeem_points} points required to redeem."}, status=status.HTTP_400_BAD_REQUEST)
    if points > account.points_balance:
        return Response({"detail": "Insufficient points balance."}, status=status.HTTP_400_BAD_REQUEST)

    cart = get_or_create_cart(request)
    cart.loyalty_points_to_redeem = points
    cart.save(update_fields=["loyalty_points_to_redeem"])
    return Response({"applied_points": points, "message": f"{points} loyalty points queued for your cart checkout."})
