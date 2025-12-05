# contests/models.py
from django.db import models
from django.contrib.auth import get_user_model
from django.utils import timezone
from django.utils.text import slugify
import uuid

from questions.models import Question
from categories.models import Category

User = get_user_model()

class Contest(models.Model):
    """Model for time-bound contests with prizes"""
    # Basic contest info
    title = models.CharField(max_length=255)
    slug = models.SlugField(unique=True, max_length=255)
    description = models.TextField()
    image = models.ImageField(upload_to='contest_images/', blank=True, null=True)

    # Contest category
    category = models.ForeignKey(
        Category,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='contests'
    )

    # Contest timing
    start_time = models.DateTimeField()
    end_time = models.DateTimeField()
    duration_minutes = models.PositiveIntegerField(default=30)  # Duration in minutes

    # Questions for the contest
    questions = models.ManyToManyField(Question, through='ContestQuestion')

    # Entry requirements
    entry_fee_coins = models.PositiveIntegerField(default=0)  # Cost in coins
    free_for_subscribers = models.BooleanField(default=True)  # Free for subscribers?

    # Prize distribution
    total_prize = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)  # Total prize in BDT
    first_place_percentage = models.PositiveIntegerField(default=60)  # % for first place
    second_place_percentage = models.PositiveIntegerField(default=30)  # % for second place
    third_place_percentage = models.PositiveIntegerField(default=10)  # % for third place

    # Metadata
    created_by = models.ForeignKey(User, on_delete=models.CASCADE, related_name='created_contests')
    created_at = models.DateTimeField(auto_now_add=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['-start_time']

    def __str__(self):
        return self.title

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.title)
        super().save(*args, **kwargs)

    def get_status(self):
        now = timezone.now()
        if now < self.start_time:
            return 'upcoming'
        elif now >= self.start_time and now < self.end_time:
            return 'ongoing'
        else:
            return 'completed'

    def get_participant_count(self):
        return ContestParticipation.objects.filter(contest=self).count()

    def calculate_first_prize(self):
        return (self.total_prize * self.first_place_percentage) / 100

    def calculate_second_prize(self):
        return (self.total_prize * self.second_place_percentage) / 100

    def calculate_third_prize(self):
        return (self.total_prize * self.third_place_percentage) / 100

    def get_top_participants(self, limit=10):
        """Get top participants for a completed contest"""
        return ContestParticipation.objects.filter(
            contest=self,
            status='completed'
        ).order_by('-score', 'completion_time')[:limit]

class ContestQuestion(models.Model):
    """Through model for ordering questions in contests"""
    contest = models.ForeignKey(Contest, on_delete=models.CASCADE)
    question = models.ForeignKey(Question, on_delete=models.CASCADE)
    order = models.PositiveIntegerField(default=0)
    points = models.PositiveIntegerField(default=1)  # Points for this specific question in the contest

    class Meta:
        ordering = ['order']
        unique_together = ('contest', 'question')

    def __str__(self):
        return f"{self.contest.title} - Q{self.order}"

class ContestParticipation(models.Model):
    """Tracks user participation in contests"""
    STATUS_CHOICES = (
        ('registered', 'Registered'),
        ('in_progress', 'In Progress'),
        ('completed', 'Completed'),
        ('timed_out', 'Timed Out'),
        ('disqualified', 'Disqualified'),
    )

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='contest_participations')
    contest = models.ForeignKey(Contest, on_delete=models.CASCADE, related_name='participations')

    # Unique reference ID for this participation
    reference_id = models.UUIDField(default=uuid.uuid4, editable=False, unique=True)

    # Participation tracking
    registration_time = models.DateTimeField(auto_now_add=True)
    start_time = models.DateTimeField(null=True, blank=True)
    completion_time = models.DateTimeField(null=True, blank=True)
    score = models.PositiveIntegerField(default=0)
    rank = models.PositiveIntegerField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='registered')
    prize_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    prize_paid = models.BooleanField(default=False)

    class Meta:
        unique_together = ('user', 'contest')
        ordering = ['-registration_time']

    def __str__(self):
        return f"{self.user.username} - {self.contest.title}"

    def calculate_time_taken(self):
        """Calculate the time taken to complete the contest"""
        if self.completion_time and self.start_time:
            return self.completion_time - self.start_time
        return None

class ContestAnswer(models.Model):
    """Stores participant answers for contest questions"""
    participation = models.ForeignKey(ContestParticipation, on_delete=models.CASCADE, related_name='answers')
    question = models.ForeignKey(Question, on_delete=models.CASCADE)
    selected_options = models.CharField(max_length=100)  # Comma-separated option IDs
    is_correct = models.BooleanField(default=False)
    time_taken = models.DurationField(null=True, blank=True)

    class Meta:
        unique_together = ('participation', 'question')

    def __str__(self):
        return f"{self.participation.user.username} - {self.question.question_text[:30]}"

class ContestLeaderboard(models.Model):
    """Cached leaderboard for quick access"""
    contest = models.ForeignKey(Contest, on_delete=models.CASCADE, related_name='leaderboard_entries')
    participation = models.OneToOneField(ContestParticipation, on_delete=models.CASCADE)
    rank = models.PositiveIntegerField()

    class Meta:
        ordering = ['rank']
        unique_together = ('contest', 'rank')

    def __str__(self):
        return f"{self.contest.title} - Rank {self.rank} - {self.participation.user.username}"