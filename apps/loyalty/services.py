from decimal import Decimal
from django.db import IntegrityError, transaction
from apps.accounts.models import CustomerProfile
from apps.loyalty.models import LoyaltyAccount, LoyaltyTransaction, Referral, RewardRule
from apps.notifications.models import Notification


def get_active_reward_rule():
    rule = RewardRule.objects.filter(is_active=True).first()
    if not rule:
        rule = RewardRule.objects.create()
    return rule


@transaction.atomic
def ensure_loyalty_account(user):
    account, created = LoyaltyAccount.objects.get_or_create(user=user)
    if created:
        rule = get_active_reward_rule()
        if rule.signup_bonus_points > 0:
            award_points(
                user=user,
                points=rule.signup_bonus_points,
                tx_type=LoyaltyTransaction.TX_BONUS,
                description="Welcome bonus for joining AlphaMart Rewards",
                reference_id=f"SIGNUP-{user.id}",
            )
    return account


@transaction.atomic
def award_points(user, points: int, tx_type: str, description: str, reference_id: str = ""):
    if points <= 0:
        return None
    account, _ = LoyaltyAccount.objects.select_for_update().get_or_create(user=user)
    if reference_id and LoyaltyTransaction.objects.filter(
        account=account, tx_type=tx_type, reference_id=reference_id
    ).exists():
        return None
    try:
        tx = LoyaltyTransaction.objects.create(
            account=account,
            tx_type=tx_type,
            points=points,
            description=description,
            reference_id=reference_id,
        )
    except IntegrityError:
        return None
    account.points_balance += points
    account.lifetime_points += points
    account.recalculate_tier()
    account.save(update_fields=["points_balance", "lifetime_points", "tier", "updated_at"])
    Notification.objects.create(
        user=user,
        category="loyalty",
        title=f"+{points} Loyalty Points Earned",
        message=description,
        link="/account/loyalty/",
    )
    return tx


@transaction.atomic
def redeem_points(user, points: int, description: str, reference_id: str = ""):
    if points <= 0:
        raise ValueError("Points to redeem must be positive.")
    account = LoyaltyAccount.objects.select_for_update().get(user=user)
    if account.points_balance < points:
        raise ValueError("Insufficient loyalty points balance.")
    if reference_id and LoyaltyTransaction.objects.filter(
        account=account, tx_type=LoyaltyTransaction.TX_REDEEM, reference_id=reference_id
    ).exists():
        return None
    tx = LoyaltyTransaction.objects.create(
        account=account,
        tx_type=LoyaltyTransaction.TX_REDEEM,
        points=-points,
        description=description,
        reference_id=reference_id,
    )
    account.points_balance -= points
    account.save(update_fields=["points_balance", "updated_at"])
    return tx


@transaction.atomic
def process_referral(new_user, referral_code: str):
    code = (referral_code or "").strip().upper()
    if not code:
        return None
    profile = CustomerProfile.objects.filter(referral_code=code).select_related("user").first()
    if not profile or profile.user_id == new_user.id:
        return None
    if Referral.objects.filter(referred_user=new_user).exists():
        return None
    rule = get_active_reward_rule()
    referral = Referral.objects.create(
        referrer=profile.user,
        referred_user=new_user,
        code_used=code,
        points_awarded=rule.referral_referrer_points,
        rewarded=True,
    )
    award_points(
        user=profile.user,
        points=rule.referral_referrer_points,
        tx_type=LoyaltyTransaction.TX_REFERRAL,
        description=f"Referral reward for inviting {new_user.username}",
        reference_id=f"REF-R-{new_user.id}",
    )
    award_points(
        user=new_user,
        points=rule.referral_referee_points,
        tx_type=LoyaltyTransaction.TX_REFERRAL,
        description=f"Referred welcome reward using code {code}",
        reference_id=f"REF-U-{new_user.id}",
    )
    return referral


def calculate_order_points(order_subtotal: Decimal) -> int:
    rule = get_active_reward_rule()
    if order_subtotal <= 0:
        return 0
    return int((order_subtotal / Decimal("100")) * rule.points_per_100_inr)
