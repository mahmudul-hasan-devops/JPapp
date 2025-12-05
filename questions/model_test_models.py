#questions/model_test_models.py

from django.db import models
from django.contrib.auth import get_user_model
from django.utils import timezone
from questions.models import Question


User = get_user_model()

class ModelTest(models.Model):
    """Model for Admin-Created Tests"""
    title = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    total_marks = models.PositiveIntegerField(default=100)
    time_limit = models.PositiveIntegerField(default=60)  # Time limit in minutes

    # Questions in this test
    questions = models.ManyToManyField(Question, through='ModelTestQuestion')

    # Access control
    requires_subscription = models.BooleanField(default=True)
    attempt_limit = models.PositiveIntegerField(default=3)  # Number of attempts allowed

    # Metadata
    created_by = models.ForeignKey(User, on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return self.title

    def get_question_count(self):
        return self.questions.count()

    def get_total_points(self):
        """Calculate actual total points based on question points"""
        return sum(q.points for q in self.questions.all())

    def get_categories(self):
        """Get all categories this test covers"""
        categories = set()
        for question in self.questions.all():
            for category in question.categories.all():
                categories.add(category)
        return categories

class ModelTestQuestion(models.Model):
    """Through model for ordering questions in model tests"""
    model_test = models.ForeignKey(ModelTest, on_delete=models.CASCADE)
    question = models.ForeignKey(Question, on_delete=models.CASCADE)
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['order']
        unique_together = ('model_test', 'question')

    def __str__(self):
        return f"{self.model_test.title} - Q{self.order}"

class UserModelTestAttempt(models.Model):
    """Tracks user attempts at model tests"""
    STATUS_CHOICES = (
        ('in_progress', 'In Progress'),
        ('completed', 'Completed'),
        ('timed_out', 'Timed Out'),
    )

    user = models.ForeignKey(User, on_delete=models.CASCADE)
    model_test = models.ForeignKey(ModelTest, on_delete=models.CASCADE)
    start_time = models.DateTimeField(auto_now_add=True)
    end_time = models.DateTimeField(null=True, blank=True)
    score = models.PositiveIntegerField(default=0)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='in_progress')

    class Meta:
        ordering = ['-start_time']

    def __str__(self):
        return f"{self.user.username} - {self.model_test.title} - {self.start_time}"

    def calculate_score(self):
        """Calculate total score based on correct answers"""
        correct_answers = UserModelTestAnswer.objects.filter(
            attempt=self,
            is_correct=True
        ).count()

        # Get total points from correct answers
        total_points = sum(
            answer.question.points
            for answer in UserModelTestAnswer.objects.filter(attempt=self, is_correct=True)
        )

        self.score = total_points
        self.save()
        return self.score

    def is_timed_out(self):
        """Check if the test is timed out"""
        if not self.end_time:
            time_elapsed = timezone.now() - self.start_time
            return time_elapsed.total_seconds() / 60 > self.model_test.time_limit
        return False

    def complete_test(self):
        """Mark the test as completed"""
        self.end_time = timezone.now()
        self.status = 'completed'
        self.calculate_score()
        self.save()

class UserModelTestAnswer(models.Model):
    """Stores user answers for model test questions"""
    attempt = models.ForeignKey(UserModelTestAttempt, on_delete=models.CASCADE, related_name='answers')
    question = models.ForeignKey(Question, on_delete=models.CASCADE)
    selected_options = models.CharField(max_length=100)  # Comma-separated option IDs
    is_correct = models.BooleanField(default=False)
    time_taken = models.DurationField(null=True, blank=True)

    class Meta:
        unique_together = ('attempt', 'question')

    def __str__(self):
        return f"{self.attempt.user.username} - {self.question.question_text[:30]}"