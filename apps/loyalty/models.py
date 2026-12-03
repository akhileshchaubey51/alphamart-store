from decimal import Decimal
from django.conf import settings
from django.db import models


class LoyaltyAccount(models.Model):
    """Customer loyalty balance and dynamic membership tier."""

    TIER_BRONZE = "Bronze"
    TIER_SILVER = "Silver"
    TIER_GOLD = "Gold"
    TIER_PLATINUM = "Platinum"

    TIER_CHOICES = [
        (TIER_BRONZE, "Bronze"),
        (TIER_SILVER, "Silver"),
        (TIER_GOLD, "Gold"),
        (TIER_PLATINUM, "Platinum"),
    ]

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="loyalty")
    points_balance = models.PositiveIntegerField(default=0)
    lifetime_points = models.PositiveIntegerField(default=0)
    tier = models.CharField(max_length=20, choices=TIER_CHOICES, default=TIER_BRONZE)
    updated_at = models.DateTimeField(auto_now=True)

    def recalculate_tier(self):
        pts = self.lifetime_points
        if pts >= 5000:
            self.tier = self.TIER_PLATINUM
        elif pts >= 2000:
            self.tier = self.TIER_GOLD
        elif pts >= 500:
            self.tier = self.TIER_SILVER
        else:
            self.tier = self.TIER_BRONZE

    @property
    def tier_discount_percent(self):
        return {"Bronze": 0, "Silver": 3, "Gold": 5, "Platinum": 10}.get(self.tier, 0)

    def __str__(self):
        return f"Loyalty({self.user.username}: {self.points_balance} pts - {self.tier})"


class LoyaltyTransaction(models.Model):
    """Immutable ledger of loyalty points earned and redeemed."""

    TX_EARN = "earn"
    TX_REDEEM = "redeem"
    TX_REFERRAL = "referral"
    TX_BONUS = "bonus"
    TX_EXPIRE = "expire"

    TX_CHOICES = [
        (TX_EARN, "Purchase Earned"),
        (TX_REDEEM, "Redeemed"),
        (TX_REFERRAL, "Referral Bonus"),
        (TX_BONUS, "Promotional Bonus"),
        (TX_EXPIRE, "Adjustment"),
    ]

    account = models.ForeignKey(LoyaltyAccount, on_delete=models.CASCADE, related_name="transactions")
    tx_type = models.CharField(max_length=20, choices=TX_CHOICES)
    points = models.IntegerField()
    description = models.CharField(max_length=220)
    reference_id = models.CharField(max_length=80, blank=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["account", "tx_type", "reference_id"],
                condition=~models.Q(reference_id=""),
                name="unique_loyalty_tx_reference",
            )
        ]

    def __str__(self):
        return f"{self.tx_type} ({self.points} pts)"


class RewardRule(models.Model):
    """Admin-configurable loyalty program parameters."""

    name = models.CharField(max_length=120, unique=True, default="Default Program")
    points_per_100_inr = models.PositiveIntegerField(default=5)
    point_value_inr = models.DecimalField(max_digits=6, decimal_places=2, default=Decimal("1.00"))
    min_redeem_points = models.PositiveIntegerField(default=50)
    max_redeem_percent = models.PositiveIntegerField(default=30)
    signup_bonus_points = models.PositiveIntegerField(default=100)
    referral_referrer_points = models.PositiveIntegerField(default=200)
    referral_referee_points = models.PositiveIntegerField(default=150)
    is_active = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.name


class Referral(models.Model):
    """Tracks customer referrals and prevents duplicate referral rewards."""

    referrer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="referrals_sent")
    referred_user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="referred_by_record"
    )
    code_used = models.CharField(max_length=16)
    points_awarded = models.PositiveIntegerField(default=0)
    rewarded = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Referral({self.referrer.username} -> {self.referred_user.username})"
