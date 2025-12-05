# analytics/models.py
from django.db import models
from django.contrib.auth import get_user_model
from django.utils import timezone

from categories.models import Category
from questions.models import Question

User = get_user_model()

class UserCategoryPerformance(models.Model):
    """Analytics model for tracking user performance by category"""
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='category_performance')
    category = models.ForeignKey(Category, on_delete=models.CASCADE)

    # Performance metrics
    total_questions_attempted = models.PositiveIntegerField(default=0)
    correct_answers = models.PositiveIntegerField(default=0)
    total_time_spent = models.DurationField(default=timezone.timedelta)

    # Last activity
    last_activity = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('user', 'category')
        ordering = ['-last_activity']

    def __str__(self):
        return f"{self.user.username} - {self.category.name}"

    def accuracy(self):
        """Calculate accuracy percentage"""
        if self.total_questions_attempted == 0:
            return 0
        return round((self.correct_answers / self.total_questions_attempted) * 100, 2)

    def average_time_per_question(self):
        """Calculate average time spent per question in seconds"""
        if self.total_questions_attempted == 0:
            return 0
        return self.total_time_spent.total_seconds() / self.total_questions_attempted

class UserWeakArea(models.Model):
    """Analytics model for tracking user weak areas"""
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='weak_areas')
    category = models.ForeignKey(Category, on_delete=models.CASCADE)

    # Performance metrics
    accuracy = models.FloatField()  # Percentage
    questions_attempted = models.PositiveIntegerField()

    # Generated date
    generated_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['accuracy', '-questions_attempted']

    def __str__(self):
        return f"{self.user.username} - {self.category.name} - {self.accuracy}%"

class UserActivityLog(models.Model):
    """Track user activity for analytics"""
    ACTIVITY_TYPES = (
        ('login', 'Login'),
        ('question_attempt', 'Question Attempt'),
        ('contest_participation', 'Contest Participation'),
        ('subscription_purchase', 'Subscription Purchase'),
        ('coin_purchase', 'Coin Purchase'),
        ('resume_creation', 'Resume Creation'),
    )

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='activity_logs')
    activity_type = models.CharField(max_length=30, choices=ACTIVITY_TYPES)
    details = models.JSONField(default=dict)  # Additional details about the activity
    timestamp = models.DateTimeField(auto_now_add=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        ordering = ['-timestamp']

    def __str__(self):
        return f"{self.user.username} - {self.activity_type} - {self.timestamp}"

class DailyUserStatistics(models.Model):
    """Daily statistics for users"""
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='daily_stats')
    date = models.DateField()

    # Daily metrics
    questions_attempted = models.PositiveIntegerField(default=0)
    correct_answers = models.PositiveIntegerField(default=0)
    time_spent = models.DurationField(default=timezone.timedelta)
    contests_participated = models.PositiveIntegerField(default=0)

    class Meta:
        unique_together = ('user', 'date')
        ordering = ['-date']

    def __str__(self):
        return f"{self.user.username} - {self.date}"

class GlobalStatistics(models.Model):
    """Global platform statistics"""
    date = models.DateField(unique=True)

    # Daily statistics
    active_users = models.PositiveIntegerField(default=0)
    new_users = models.PositiveIntegerField(default=0)
    questions_attempted = models.PositiveIntegerField(default=0)
    contest_participants = models.PositiveIntegerField(default=0)
    subscription_purchases = models.PositiveIntegerField(default=0)
    total_revenue = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)

    class Meta:
        ordering = ['-date']

    def __str__(self):
        return f"Global Stats - {self.date}"