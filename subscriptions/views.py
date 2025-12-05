from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.utils import timezone
from django.db import transaction
from django.core.paginator import Paginator

from .models import (
    SubscriptionPlan, Subscription, CoinPackage, CoinPurchase,
    ManualDeposit, WithdrawalRequest
)

@login_required
def subscription_plans(request):
    """Display available subscription plans"""
    plans = SubscriptionPlan.objects.filter(is_active=True)

    # Check if user has an active subscription
    active_subscription = None
    try:
        active_subscription = Subscription.objects.get(
            user=request.user,
            is_active=True,
            expiry_date__gt=timezone.now()
        )
    except Subscription.DoesNotExist:
        pass

    context = {
        'plans': plans,
        'active_subscription': active_subscription,
        'user_wallet_bdt': request.user.wallet_bdt,
    }

    return render(request, 'subscriptions/plans.html', context)

@login_required
def subscribe_with_wallet(request, plan_id):
    """Subscribe using wallet BDT balance"""
    plan = get_object_or_404(SubscriptionPlan, id=plan_id, is_active=True)

    # Check if user already has an active subscription
    try:
        active_sub = Subscription.objects.get(
            user=request.user,
            is_active=True,
            expiry_date__gt=timezone.now()
        )
        messages.info(request, f'You already have an active subscription until {active_sub.expiry_date.date()}.')
        return redirect('subscription_plans')
    except Subscription.DoesNotExist:
        pass

    # Check if user has sufficient balance
    if request.user.wallet_bdt < plan.price:
        messages.error(request, f'Insufficient balance. You need {plan.price} BDT but have {request.user.wallet_bdt} BDT.')
        return redirect('subscription_plans')

    if request.method == 'POST':
        try:
            with transaction.atomic():
                # Deduct amount from wallet
                request.user.wallet_bdt -= plan.price
                request.user.save()

                # Calculate expiry date
                start_date = timezone.now()
                expiry_date = start_date + timezone.timedelta(days=plan.get_duration_days())

                # Create subscription
                subscription = Subscription.objects.create(
                    user=request.user,
                    plan=plan,
                    start_date=start_date,
                    expiry_date=expiry_date,
                    payment_status='completed',
                    payment_method='wallet_bdt',
                    amount_paid=plan.price,
                    is_active=True
                )

                messages.success(request, f'Successfully subscribed to {plan.name}!')
                return redirect('subscription_detail', subscription_id=subscription.subscription_id)

        except Exception as e:
            messages.error(request, 'An error occurred while processing your subscription.')
            return redirect('subscription_plans')

    context = {
        'plan': plan,
        'user_wallet_bdt': request.user.wallet_bdt,
    }

    return render(request, 'subscriptions/subscribe_wallet.html', context)

@login_required
def subscribe_with_deposit(request, plan_id):
    """Subscribe using manual deposit"""
    plan = get_object_or_404(SubscriptionPlan, id=plan_id, is_active=True)

    # Check if user already has an active subscription
    try:
        active_sub = Subscription.objects.get(
            user=request.user,
            is_active=True,
            expiry_date__gt=timezone.now()
        )
        messages.info(request, f'You already have an active subscription until {active_sub.expiry_date.date()}.')
        return redirect('subscription_plans')
    except Subscription.DoesNotExist:
        pass

    if request.method == 'POST':
        payment_method = request.POST.get('payment_method')
        transaction_id = request.POST.get('transaction_id')
        sender_number = request.POST.get('sender_number', '')

        if not payment_method or not transaction_id:
            messages.error(request, 'Please provide all required information.')
            return redirect('subscribe_with_deposit', plan_id=plan.id)

        try:
            with transaction.atomic():
                # Create manual deposit
                deposit = ManualDeposit.objects.create(
                    user=request.user,
                    amount=plan.price,
                    payment_method=payment_method,
                    transaction_id=transaction_id,
                    sender_number=sender_number,
                    status='pending'
                )

                # Create pending subscription
                start_date = timezone.now()
                expiry_date = start_date + timezone.timedelta(days=plan.get_duration_days())

                subscription = Subscription.objects.create(
                    user=request.user,
                    plan=plan,
                    start_date=start_date,
                    expiry_date=expiry_date,
                    payment_status='pending',
                    payment_method='manual_deposit',
                    transaction_id=f"DEP-{deposit.id}",
                    amount_paid=plan.price,
                    is_active=False
                )

                messages.success(request, 'Your deposit has been submitted for review. Your subscription will be activated once approved.')
                return redirect('subscription_detail', subscription_id=subscription.subscription_id)

        except Exception as e:
            messages.error(request, 'An error occurred while processing your request.')
            return redirect('subscription_plans')

    context = {
        'plan': plan,
    }

    return render(request, 'subscriptions/subscribe_deposit.html', context)

@login_required
def subscription_detail(request, subscription_id):
    """View subscription details"""
    subscription = get_object_or_404(
        Subscription,
        subscription_id=subscription_id,
        user=request.user
    )

    context = {
        'subscription': subscription,
        'days_remaining': subscription.days_remaining() if subscription.is_active else 0,
    }

    return render(request, 'subscriptions/detail.html', context)

@login_required
def coin_packages(request):
    """Display available coin packages"""
    packages = CoinPackage.objects.filter(is_active=True)

    context = {
        'packages': packages,
        'user_coins': request.user.wallet,
        'user_wallet_bdt': request.user.wallet_bdt,
    }

    return render(request, 'subscriptions/coin_packages.html', context)

@login_required
def buy_coins_with_wallet(request, package_id):
    """Buy coins using wallet BDT balance"""
    package = get_object_or_404(CoinPackage, id=package_id, is_active=True)

    # Check if user has sufficient balance
    if request.user.wallet_bdt < package.price:
        messages.error(request, f'Insufficient balance. You need {package.price} BDT but have {request.user.wallet_bdt} BDT.')
        return redirect('coin_packages')

    if request.method == 'POST':
        try:
            with transaction.atomic():
                # Deduct amount from wallet
                request.user.wallet_bdt -= package.price
                request.user.wallet += package.coins
                request.user.save()

                # Create purchase record
                purchase = CoinPurchase.objects.create(
                    user=request.user,
                    package=package,
                    payment_method='wallet_bdt',
                    status='completed',
                    amount=package.price,
                    coins_received=package.coins,
                    completed_at=timezone.now()
                )

                messages.success(request, f'Successfully purchased {package.coins} coins!')
                return redirect('wallet')

        except Exception as e:
            messages.error(request, 'An error occurred while processing your purchase.')
            return redirect('coin_packages')

    context = {
        'package': package,
        'user_wallet_bdt': request.user.wallet_bdt,
    }

    return render(request, 'subscriptions/buy_coins_wallet.html', context)

@login_required
def buy_coins_with_deposit(request, package_id):
    """Buy coins using manual deposit"""
    package = get_object_or_404(CoinPackage, id=package_id, is_active=True)

    if request.method == 'POST':
        payment_method = request.POST.get('payment_method')
        transaction_id = request.POST.get('transaction_id')
        sender_number = request.POST.get('sender_number', '')

        if not payment_method or not transaction_id:
            messages.error(request, 'Please provide all required information.')
            return redirect('buy_coins_with_deposit', package_id=package.id)

        try:
            with transaction.atomic():
                # Create manual deposit
                deposit = ManualDeposit.objects.create(
                    user=request.user,
                    amount=package.price,
                    payment_method=payment_method,
                    transaction_id=transaction_id,
                    sender_number=sender_number,
                    status='pending'
                )

                # Create pending coin purchase
                purchase = CoinPurchase.objects.create(
                    user=request.user,
                    package=package,
                    payment_method='manual_deposit',
                    status='pending',
                    transaction_id=f"DEP-{deposit.id}",
                    amount=package.price,
                    coins_received=package.coins
                )

                messages.success(request, 'Your deposit has been submitted for review. Coins will be added once approved.')
                return redirect('wallet')

        except Exception as e:
            messages.error(request, 'An error occurred while processing your request.')
            return redirect('coin_packages')

    context = {
        'package': package,
    }

    return render(request, 'subscriptions/buy_coins_deposit.html', context)

@login_required
def manual_deposit(request):
    """Manual deposit page"""
    if request.method == 'POST':
        amount = request.POST.get('amount')
        payment_method = request.POST.get('payment_method')
        transaction_id = request.POST.get('transaction_id')
        sender_number = request.POST.get('sender_number', '')

        try:
            amount = float(amount)
            if amount < 10:
                messages.error(request, 'Minimum deposit amount is 10 BDT.')
                return redirect('manual_deposit')
        except (ValueError, TypeError):
            messages.error(request, 'Please enter a valid amount.')
            return redirect('manual_deposit')

        if not payment_method or not transaction_id:
            messages.error(request, 'Please provide all required information.')
            return redirect('manual_deposit')

        try:
            deposit = ManualDeposit.objects.create(
                user=request.user,
                amount=amount,
                payment_method=payment_method,
                transaction_id=transaction_id,
                sender_number=sender_number,
                status='pending'
            )

            messages.success(request, 'Your deposit request has been submitted for review.')
            return redirect('wallet')

        except Exception as e:
            messages.error(request, 'An error occurred while processing your request.')
            return redirect('manual_deposit')

    return render(request, 'subscriptions/manual_deposit.html')

@login_required
def wallet(request):
    """View wallet balance and transaction history"""
    # Get coin purchase history
    coin_purchases = CoinPurchase.objects.filter(
        user=request.user,
        status='completed'
    ).order_by('-created_at')

    # Get subscription history
    subscriptions = Subscription.objects.filter(
        user=request.user,
        payment_status='completed'
    ).order_by('-created_at')

    # Get manual deposits
    deposits = ManualDeposit.objects.filter(
        user=request.user
    ).order_by('-created_at')

    # Get withdrawal history
    withdrawals = WithdrawalRequest.objects.filter(
        user=request.user
    ).order_by('-request_date')

    context = {
        'coin_balance': request.user.wallet,
        'bdt_balance': request.user.wallet_bdt,
        'coin_purchases': coin_purchases,
        'subscriptions': subscriptions,
        'deposits': deposits,
        'withdrawals': withdrawals,
    }

    return render(request, 'subscriptions/wallet.html', context)

@login_required
def withdraw_funds(request):
    """Request withdrawal of contest winnings"""
    if request.method == 'POST':
        amount = request.POST.get('amount')
        payment_method = request.POST.get('payment_method')
        account_number = request.POST.get('account_number')

        try:
            from decimal import Decimal
            amount = Decimal(str(amount))
            if amount <= 0:
                raise ValueError("Amount must be greater than 0")
        except (ValueError, TypeError):
            messages.error(request, 'Please enter a valid amount.')
            return redirect('withdraw_funds')

        # Check if user has sufficient balance
        if request.user.wallet_bdt < amount:
            messages.error(request, f'Insufficient balance. Available: {request.user.wallet_bdt} BDT')
            return redirect('withdraw_funds')

        # Check minimum withdrawal amount (50 BDT)
        if amount < 50:
            messages.error(request, 'Minimum withdrawal amount is 50 BDT.')
            return redirect('withdraw_funds')

        # Validate required fields
        if not payment_method or not account_number:
            messages.error(request, 'Please provide all required information.')
            return redirect('withdraw_funds')

        # Check if user has pending withdrawal requests
        pending_requests = WithdrawalRequest.objects.filter(
            user=request.user,
            status='pending'
        ).exists()

        if pending_requests:
            messages.warning(request, 'You already have a pending withdrawal request. Please wait for it to be processed.')
            return redirect('wallet')

        try:
            with transaction.atomic():
                # Create withdrawal request
                withdrawal = WithdrawalRequest.objects.create(
                    user=request.user,
                    amount=amount,
                    payment_method=payment_method,
                    account_number=account_number,
                    status='pending'
                )

                # Reduce user's available balance
                request.user.wallet_bdt -= amount
                request.user.save()

                messages.success(request, 'Your withdrawal request has been submitted. It will be processed within 1-3 business days.')
                return redirect('wallet')

        except Exception as e:
            messages.error(request, f'An error occurred while processing your request: {str(e)}')
            return redirect('withdraw_funds')

    context = {
        'bdt_balance': request.user.wallet_bdt,
    }

    return render(request, 'subscriptions/withdraw.html', context)

@login_required
def deposit_history(request):
    """View deposit history"""
    deposits = ManualDeposit.objects.filter(user=request.user).order_by('-created_at')

    # Pagination
    paginator = Paginator(deposits, 20)
    page = request.GET.get('page')
    deposits_page = paginator.get_page(page)

    context = {
        'deposits': deposits_page,
    }

    return render(request, 'subscriptions/deposit_history.html', context)

@login_required
def purchase_history(request):
    """View purchase history"""
    # Get all purchases
    coin_purchases = CoinPurchase.objects.filter(user=request.user).order_by('-created_at')
    subscriptions = Subscription.objects.filter(user=request.user).order_by('-created_at')

    context = {
        'coin_purchases': coin_purchases,
        'subscriptions': subscriptions,
    }

    return render(request, 'subscriptions/purchase_history.html', context)
