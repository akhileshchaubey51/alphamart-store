from django.contrib import admin
from apps.accounts.models import Address, CustomerProfile, User, UserPreference
from apps.dashboard.models import AISettings, Coupon, Discount, FlashSale, GiftCard, PromotionalBanner
from apps.loyalty.models import LoyaltyAccount, LoyaltyTransaction, Referral, RewardRule
from apps.payments.models import Payment, PaymentWebhookEvent
from apps.reviews.models import ProductAnswer, ProductQuestion, Review
from apps.support.models import ContactMessage, FAQ, NewsletterSubscriber, SupportConfiguration

admin.site.register([User, CustomerProfile, Address, UserPreference])
admin.site.register([Coupon, Discount, FlashSale, PromotionalBanner, GiftCard, AISettings])
admin.site.register([LoyaltyAccount, LoyaltyTransaction, RewardRule, Referral])
admin.site.register([Payment, PaymentWebhookEvent])
admin.site.register([Review, ProductQuestion, ProductAnswer])
admin.site.register([SupportConfiguration, FAQ, NewsletterSubscriber, ContactMessage])
