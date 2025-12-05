# questions/models.py
from django.db import models
from django.contrib.auth import get_user_model
from categories.models import Category

User = get_user_model()

class Question(models.Model):
    QUESTION_TYPES = (
        ('single', 'Single Choice'),
        ('multiple', 'Multiple Choice'),
    )
    DIFFICULTY_LEVELS = (
        ('easy', 'Easy'),
        ('medium', 'Medium'),
        ('hard', 'Hard'),
    )

    question_text = models.TextField()
    question_type = models.CharField(max_length=10, choices=QUESTION_TYPES, default='single')
    difficulty = models.CharField(max_length=10, choices=DIFFICULTY_LEVELS, default='medium')
    points = models.PositiveIntegerField(default=1)
    explanation = models.TextField(blank=True, null=True)
    tags = models.CharField(max_length=255, blank=True, null=True)

    # Many-to-Many relationship with categories
    categories = models.ManyToManyField(Category, related_name='questions')

    # Image for illustrated questions
    image = models.ImageField(upload_to='question_images/', blank=True, null=True)

    # Metadata
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name='created_questions')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return self.question_text[:50]

    def get_tags_list(self):
        if self.tags:
            return [tag.strip() for tag in self.tags.split(',')]
        return []

    def correct_options(self):
        """Returns a list of correct option IDs"""
        return [option.id for option in self.options.filter(is_correct=True)]

class QuestionOption(models.Model):
    question = models.ForeignKey(Question, on_delete=models.CASCADE, related_name='options')
    option_text = models.TextField()
    is_correct = models.BooleanField(default=False)

    class Meta:
        ordering = ['id']

    def __str__(self):
        return f"{self.option_text[:30]} - {'Correct' if self.is_correct else 'Incorrect'}"

class UserAnswer(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='answers')
    question = models.ForeignKey(Question, on_delete=models.CASCADE, related_name='user_answers')
    selected_options = models.CharField(max_length=100)  # Store option IDs as comma-separated values
    is_correct = models.BooleanField(default=False)
    time_taken = models.DurationField(null=True, blank=True)

    # Track what mode the answer was given in
    MODE_CHOICES = (
        ('read', 'Read Mode'),
        ('judge_me', 'Judge Me Mode'),
        ('one_vs_one', '1 vs 1 Mode'),
        ('practice', 'Practice Mode'),
        ('contest', 'Contest'),
        ('model_test', 'Model Test'),
    )
    mode = models.CharField(max_length=10, choices=MODE_CHOICES)

    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.user.username} - {self.question.question_text[:30]}"

class QuestionBulkUpload(models.Model):
    """Model to track bulk uploads of questions"""
    file = models.FileField(upload_to='question_uploads/')
    uploaded_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True)
    upload_date = models.DateTimeField(auto_now_add=True)
    total_questions = models.PositiveIntegerField(default=0)
    successful_uploads = models.PositiveIntegerField(default=0)
    failed_uploads = models.PositiveIntegerField(default=0)
    status = models.CharField(max_length=20, default='Processing')
    log = models.TextField(blank=True)

    class Meta:
        ordering = ['-upload_date']

    def __str__(self):
        return f"Bulk upload by {self.uploaded_by} on {self.upload_date}"


class PracticeSession(models.Model):
    """Track practice sessions for daily limit enforcement"""
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='practice_sessions')
    date = models.DateField(auto_now_add=True)
    questions_count = models.PositiveIntegerField(default=0)
    completed = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        # Ensure only one practice session per day for free users
        unique_together = ('user', 'date')
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.user.username} - {self.date} - {self.questions_count} questions"