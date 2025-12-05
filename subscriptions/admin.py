from django.contrib import admin

from .models import SubscriptionPlan, Subscription, CoinPackage, CoinPurchase, WithdrawalRequest



@admin.register(CoinPackage)
class CoinPackageAdmin(admin.ModelAdmin):
    list_display = ('name', 'coins', 'price', 'is_active')
    list_filter = ('is_active',)
    search_fields = ('name', 'description')


admin.site.register(Subscription)
admin.site.register(SubscriptionPlan)
admin.site.register(CoinPurchase)
admin.site.register(WithdrawalRequest)

