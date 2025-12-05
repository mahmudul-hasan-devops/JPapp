from django.db import models
from django.contrib.auth import get_user_model
from django.utils import timezone
import uuid

User = get_user_model()

class SubscriptionPlan(models.Model):
    """Available subscription plans"""
    DURATION_CHOICES = (
        ('monthly', 'Monthly'),
        ('3month', '3 Months'),
        ('6month', '6 Months'),
        ('yearly', 'Yearly'),
    )

    name = models.CharField(max_length=100)
    duration = models.CharField(max_length=10, choices=DURATION_CHOICES)
    price = models.DecimalField(max_digits=10, decimal_places=2)  # Price in BDT
    coin_price = models.PositiveIntegerField(default=0)  # Price in coins
    description = models.TextField(blank=True)
    features = models.JSONField(default=list)  # List of features included
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.name} ({self.get_duration_display()}) - {self.price} BDT / {self.coin_price} Coins"

    def get_duration_days(self):
        """Get duration in days"""
        if self.duration == 'monthly':
            return 30
        elif self.duration == '3month':
            return 90
        elif self.duration == '6month':
            return 180
        elif self.duration == 'yearly':
            return 365
        return 0

class Subscription(models.Model):
    """User subscriptions"""
    PAYMENT_STATUS_CHOICES = (
        ('pending', 'Pending'),
        ('completed', 'Completed'),
        ('failed', 'Failed'),
        ('refunded', 'Refunded'),
    )

    PAYMENT_METHOD_CHOICES = (
        ('wallet_bdt', 'Wallet BDT'),
        ('manual_deposit', 'Manual Deposit'),
    )

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='subscriptions')
    plan = models.ForeignKey(SubscriptionPlan, on_delete=models.PROTECT)
    start_date = models.DateTimeField(auto_now_add=True)
    expiry_date = models.DateTimeField()
    subscription_id = models.UUIDField(default=uuid.uuid4, editable=False, unique=True)

    # Payment details
    payment_status = models.CharField(max_length=20, choices=PAYMENT_STATUS_CHOICES, default='pending')
    payment_method = models.CharField(max_length=20, choices=PAYMENT_METHOD_CHOICES, default='wallet_bdt')
    transaction_id = models.CharField(max_length=255, blank=True)
    amount_paid = models.DecimalField(max_digits=10, decimal_places=2)

    # Status
    is_active = models.BooleanField(default=False)

    # Metadata
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-start_date']

    def __str__(self):
        return f"{self.user.username} - {self.plan.name} - {self.is_active}"

    def is_expired(self):
        """Check if subscription is expired"""
        return timezone.now() > self.expiry_date

    def days_remaining(self):
        """Calculate days remaining in subscription"""
        if self.is_expired():
            return 0
        delta = self.expiry_date - timezone.now()
        return delta.days

    def activate(self):
        """Activate a subscription after payment confirmation"""
        self.is_active = True
        self.payment_status = 'completed'
        self.save()

class CoinPackage(models.Model):
    """Coin packages for purchase"""
    name = models.CharField(max_length=100)
    coins = models.PositiveIntegerField()
    price = models.DecimalField(max_digits=10, decimal_places=2)  # Price in BDT
    is_active = models.BooleanField(default=True)
    display_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['display_order', 'price']

    def __str__(self):
        return f"{self.name} - {self.coins} coins - {self.price} BDT"

class CoinPurchase(models.Model):
    """Coin purchase transactions"""
    STATUS_CHOICES = (
        ('pending', 'Pending'),
        ('completed', 'Completed'),
        ('failed', 'Failed'),
        ('processing', 'Processing'),
    )

    PAYMENT_METHOD_CHOICES = (
        ('wallet_bdt', 'Wallet BDT'),
        ('manual_deposit', 'Manual Deposit'),
    )

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='coin_purchases')
    package = models.ForeignKey(CoinPackage, on_delete=models.PROTECT)
    payment_method = models.CharField(max_length=20, choices=PAYMENT_METHOD_CHOICES, default='wallet_bdt')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    transaction_id = models.CharField(max_length=255, blank=True)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    coins_received = models.PositiveIntegerField(default=0)

    created_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(blank=True, null=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.user.username} - {self.package.name} - {self.status}"

class ManualDeposit(models.Model):
    """Manual deposit requests"""
    STATUS_CHOICES = (
        ('pending', 'Pending'),
        ('approved', 'Approved'),
        ('rejected', 'Rejected'),
        ('processing', 'Processing'),
    )

    PAYMENT_METHOD_CHOICES = (
        ('bkash', 'bKash'),
        ('nagad', 'Nagad'),
        ('rocket', 'Rocket'),
        ('bank_transfer', 'Bank Transfer'),
    )

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='manual_deposits')
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    payment_method = models.CharField(max_length=20, choices=PAYMENT_METHOD_CHOICES)
    transaction_id = models.CharField(max_length=100)
    sender_number = models.CharField(max_length=20, blank=True)

    # Admin fields
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    admin_notes = models.TextField(blank=True)
    approved_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='approved_deposits'
    )

    # Metadata
    created_at = models.DateTimeField(auto_now_add=True)
    processed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.user.username} - {self.amount} BDT - {self.status}"

    def approve_deposit(self, approved_by_user):
        """Approve deposit and handle related transactions"""
        from django.db import transaction

        with transaction.atomic():
            # Check if this deposit is linked to a coin purchase or subscription
            coin_purchase = CoinPurchase.objects.filter(
                transaction_id=f"DEP-{self.id}",
                user=self.user,
                status='pending'
            ).first()

            subscription = Subscription.objects.filter(
                transaction_id=f"DEP-{self.id}",
                user=self.user,
                payment_status='pending'
            ).first()

            if coin_purchase:
                # This is for coin purchase - only activate the purchase, don't add BDT
                coin_purchase.status = 'completed'
                coin_purchase.completed_at = timezone.now()
                coin_purchase.save()

                # Add coins to user wallet
                self.user.wallet += coin_purchase.coins_received
                self.user.save()

            elif subscription:
                # This is for subscription - only activate the subscription
                subscription.payment_status = 'completed'
                subscription.is_active = True
                subscription.save()

            else:
                # This is a direct deposit - add to BDT balance
                self.user.wallet_bdt += self.amount
                self.user.save()

            # Update deposit status
            self.status = 'approved'
            self.approved_by = approved_by_user
            self.processed_at = timezone.now()
            self.save()

class WithdrawalRequest(models.Model):
    """Withdrawal requests for contest winnings"""
    STATUS_CHOICES = (
        ('pending', 'Pending'),
        ('approved', 'Approved'),
        ('rejected', 'Rejected'),
        ('completed', 'Completed'),
    )

    PAYMENT_METHOD_CHOICES = (
        ('bkash', 'bKash'),
        ('nagad', 'Nagad'),
        ('rocket', 'Rocket'),
        ('bank_transfer', 'Bank Transfer'),
    )

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='withdrawal_requests')
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    payment_method = models.CharField(max_length=20, choices=PAYMENT_METHOD_CHOICES)
    account_number = models.CharField(max_length=50)

    # Status
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    admin_notes = models.TextField(blank=True)
    processed_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='processed_withdrawals'
    )

    # Metadata
    request_date = models.DateTimeField(auto_now_add=True)
    processed_date = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-request_date']

    def __str__(self):
        return f"{self.user.username} - {self.amount} BDT - {self.status}"


