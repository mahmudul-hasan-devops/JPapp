from django.contrib.auth.base_user import BaseUserManager
from django.db import models
from django.contrib.auth.models import AbstractUser
from django.core.validators import RegexValidator
from django.utils.translation import gettext_lazy as _


class UserManager(BaseUserManager):
    def _create_user(self, email, password, **extra_fields):
        # Create and save a user with email and password
        if not email:
            raise ValueError("The Email must be set")
        email = self.normalize_email(email)

        # Set username to email if not provided
        if 'username' not in extra_fields:
            extra_fields['username'] = email

        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", False)
        extra_fields.setdefault("is_superuser", False)
        return self._create_user(email, password, **extra_fields)

    def create_superuser(self, email, password, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)

        if extra_fields.get("is_staff") is not True:
            raise ValueError("Superuser must have is_staff=True.")
        if extra_fields.get("is_superuser") is not True:
            raise ValueError("Superuser must have is_superuser=True.")

        return self._create_user(email, password, **extra_fields)


class CustomUser(AbstractUser):
    email = models.EmailField(_('email address'), unique=True)

    # Phone number field with Bangladesh format validation
    phone_regex = RegexValidator(
        regex=r'^\+8801[3-9]\d{8}$',
        message="Phone number must be in the format: '+8801XXXXXXXXX' where X is a digit."
    )
    phone_number = models.CharField(
        validators=[phone_regex],
        max_length=14,
        blank=True,
        null=True,
        unique=True
    )

    wallet = models.PositiveIntegerField(default=0, verbose_name="Virtual Coins")
    wallet_bdt = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=0.00,
        verbose_name="BDT Balance"
    )

    is_email_verified = models.BooleanField(default=False)
    date_joined = models.DateTimeField(auto_now_add=True)
    last_modified = models.DateTimeField(auto_now=True)

    # Profile fields
    profile_picture = models.ImageField(upload_to='profile_pictures/', blank=True, null=True)
    bio = models.TextField(blank=True)

    # Fields for tracking user statistics
    total_correct_answers = models.IntegerField(default=0)
    total_questions_attempted = models.IntegerField(default=0)
    total_contests_participated = models.IntegerField(default=0)
    total_contest_wins = models.IntegerField(default=0)

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = []  # Remove email from required fields since it's the USERNAME_FIELD

    objects = UserManager()

    def __str__(self):
        return self.email

    def get_accuracy(self):
        if self.total_questions_attempted == 0:
            return 0
        return round((self.total_correct_answers / self.total_questions_attempted) * 100, 2)

class UserSession(models.Model):
    """Model to keep track of user sessions for analytics"""
    user = models.ForeignKey(CustomUser, on_delete=models.CASCADE)
    session_key = models.CharField(max_length=40)
    ip_address = models.GenericIPAddressField()
    user_agent = models.CharField(max_length=255)
    login_time = models.DateTimeField(auto_now_add=True)
    logout_time = models.DateTimeField(null=True, blank=True)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.user.email} - {self.login_time}"

class LoginAttempt(models.Model):
    """Model to track login attempts for rate limiting"""
    email = models.EmailField()
    ip_address = models.GenericIPAddressField()
    timestamp = models.DateTimeField(auto_now_add=True)
    successful = models.BooleanField(default=False)

    def __str__(self):
        status = "Successful" if self.successful else "Failed"
        return f"{self.email} - {status} - {self.timestamp}"