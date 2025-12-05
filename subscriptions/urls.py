from django.urls import path
from . import views

urlpatterns = [
    # Subscription URLs
    path('plans/', views.subscription_plans, name='subscription_plans'),
    path('subscribe/wallet/<int:plan_id>/', views.subscribe_with_wallet, name='subscribe_with_wallet'),
    path('subscribe/deposit/<int:plan_id>/', views.subscribe_with_deposit, name='subscribe_with_deposit'),
    path('detail/<uuid:subscription_id>/', views.subscription_detail, name='subscription_detail'),

    # Coin purchase URLs
    path('coins/', views.coin_packages, name='coin_packages'),
    path('coins/buy/wallet/<int:package_id>/', views.buy_coins_with_wallet, name='buy_coins_with_wallet'),
    path('coins/buy/deposit/<int:package_id>/', views.buy_coins_with_deposit, name='buy_coins_with_deposit'),

    # Wallet and transaction URLs
    path('wallet/', views.wallet, name='wallet'),
    path('deposit/', views.manual_deposit, name='manual_deposit'),
    path('withdraw/', views.withdraw_funds, name='withdraw_funds'),
    path('deposit-history/', views.deposit_history, name='deposit_history'),
    path('purchase-history/', views.purchase_history, name='purchase_history'),
]