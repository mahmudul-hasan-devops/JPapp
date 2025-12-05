# category/models.py
import logging
import time

from django.db import models, IntegrityError, transaction
from django.urls import reverse
from django.utils import timezone
from django.utils.text import slugify
from mptt.models import MPTTModel, TreeForeignKey

logger = logging.getLogger(__name__)

class Category(MPTTModel):
    """
    Hierarchical category model supporting up to 4 levels deep
    using django-mptt for efficient tree operations
    """
    name = models.CharField(max_length=100)
    slug = models.SlugField(max_length=100, unique=True)
    description = models.TextField(blank=True)
    image = models.ImageField(upload_to='category_images/', blank=True, null=True)
    parent = TreeForeignKey('self', on_delete=models.CASCADE, null=True, blank=True, related_name='children')

    # Fields for access control
    is_active = models.BooleanField(default=True)
    requires_subscription = models.BooleanField(default=False)

    # Metadata
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class MPTTMeta:
        order_insertion_by = ['name']

    class Meta:
        verbose_name = 'Category'
        verbose_name_plural = 'Categories'

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)

        # Enforce a maximum depth of 4 levels
        if self.get_level() > 3:  # 0-indexed, so level 3 is actually the 4th level
            self.parent = self.parent.parent
            super().save(*args, **kwargs)

    def get_absolute_url(self):
        return reverse('category_detail', kwargs={'slug': self.slug})
    def has_questions(self):
        """Check if category has any questions"""
        return self.questions.filter(is_active=True).exists()

    def get_user_weak_areas(self, user):
        """Get weak areas for a specific user in this category"""
        from analytics.models import UserWeakArea
        try:
            return UserWeakArea.objects.get(user=user, category=self)
        except UserWeakArea.DoesNotExist:
            return None

class CategoryLeaderboard(models.Model):
    """Stores leaderboard entries for each category"""
    category = models.ForeignKey(Category, on_delete=models.CASCADE, related_name='leaderboard_entries')
    user = models.ForeignKey('users.CustomUser', on_delete=models.CASCADE)
    score = models.IntegerField(default=0)
    time_taken = models.DurationField()  # Stored as a duration
    attempts = models.IntegerField(default=1)
    last_attempt_date = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('category', 'user')
        ordering = ['-score', 'time_taken']

    def __str__(self):
        return f"{self.user.username} - {self.category.name} - {self.score} pts"

class UserCategoryAttempt(models.Model):
    """Tracks user attempts per category per day for free users"""
    user = models.ForeignKey('users.CustomUser', on_delete=models.CASCADE)
    category = models.ForeignKey(Category, on_delete=models.CASCADE)
    date = models.DateField(default=timezone.now)
    attempts_count = models.IntegerField(default=0)
    ad_watched_count = models.IntegerField(default=0)

    class Meta:
        indexes = [
            models.Index(fields=['user', 'category', 'date']),
            models.Index(fields=['date']),
        ]
        unique_together = ('user', 'category', 'date')

    def __str__(self):
        return f"{self.user.username} - {self.category.name} - {self.date} - {self.attempts_count} attempts"

    @property
    def total_allowed_attempts(self):
        """Calculate total allowed attempts for this record"""
        return 3 + (self.ad_watched_count * 5)

    @property
    def remaining_attempts(self):
        """Calculate remaining attempts"""
        return max(0, self.total_allowed_attempts - self.attempts_count)

    @property
    def can_attempt(self):
        """Check if user can make another attempt"""
        return self.remaining_attempts > 0

    @classmethod
    def get_or_create_safe(cls, user, category, date=None):
        """Safely get or create attempt record with comprehensive error handling"""
        if date is None:
            date = timezone.now().date()

        # Try to get existing record first
        try:
            existing = cls.objects.get(user=user, category=category, date=date)
            logger.info(f"Found existing UserCategoryAttempt for user {user.id}, category {category.id}, date {date}")
            return existing
        except cls.DoesNotExist:
            pass

        # Try to create new record with retries
        max_retries = 5
        for attempt_num in range(max_retries):
            try:
                logger.info(f"Attempting to create UserCategoryAttempt (attempt {attempt_num + 1}/{max_retries})")

                # Use get_or_create with explicit field values
                attempt_record, created = cls.objects.get_or_create(
                    user=user,
                    category=category,
                    date=date,
                    defaults={
                        'attempts_count': 0,
                        'ad_watched_count': 0,
                    }
                )

                if created:
                    logger.info(f"Successfully created UserCategoryAttempt for user {user.id}, category {category.id}, date {date}")
                else:
                    logger.info(f"Found existing UserCategoryAttempt during creation attempt for user {user.id}, category {category.id}, date {date}")

                return attempt_record

            except IntegrityError as e:
                logger.warning(f"IntegrityError on attempt {attempt_num + 1}: {e}")
                # Try to get the record that was created by another process
                try:
                    existing = cls.objects.get(user=user, category=category, date=date)
                    logger.info(f"Retrieved existing record after IntegrityError")
                    return existing
                except cls.DoesNotExist:
                    # Record still doesn't exist, wait and retry
                    if attempt_num < max_retries - 1:
                        time.sleep(0.1 * (attempt_num + 1))  # Exponential backoff
                        continue
                    else:
                        logger.error(f"Failed to create or retrieve UserCategoryAttempt after {max_retries} attempts")
                        return None

            except Exception as e:
                logger.error(f"Unexpected error creating UserCategoryAttempt on attempt {attempt_num + 1}: {e}")
                if attempt_num < max_retries - 1:
                    time.sleep(0.1 * (attempt_num + 1))  # Exponential backoff
                    continue
                else:
                    logger.error(f"Failed to create UserCategoryAttempt after {max_retries} attempts due to unexpected error")
                    return None

        # If all retries failed, try one more time to get existing record
        try:
            existing = cls.objects.get(user=user, category=category, date=date)
            logger.info(f"Final attempt: found existing UserCategoryAttempt")
            return existing
        except cls.DoesNotExist:
            logger.error(f"Final attempt: UserCategoryAttempt still doesn't exist")
            return None

    def increment_attempt(self):
        """Safely increment attempt count"""
        try:
            with transaction.atomic():
                # Use F() expression to avoid race conditions
                updated = self.__class__.objects.filter(id=self.id).update(
                    attempts_count=models.F('attempts_count') + 1
                )
                if updated:
                    self.refresh_from_db()
                    logger.info(f"Successfully incremented attempts for UserCategoryAttempt {self.id}")
                else:
                    logger.warning(f"Failed to increment attempts for UserCategoryAttempt {self.id}")
        except Exception as e:
            logger.error(f"Error incrementing attempt for UserCategoryAttempt {self.id}: {e}")
            # Fallback to regular increment
            try:
                self.attempts_count += 1
                self.save()
                logger.info(f"Fallback increment successful for UserCategoryAttempt {self.id}")
            except Exception as fallback_e:
                logger.error(f"Fallback increment also failed for UserCategoryAttempt {self.id}: {fallback_e}")

    def increment_ad_watched(self):
        """Safely increment ad watched count"""
        try:
            with transaction.atomic():
                updated = self.__class__.objects.filter(id=self.id).update(
                    ad_watched_count=models.F('ad_watched_count') + 1
                )
                if updated:
                    self.refresh_from_db()
                    logger.info(f"Successfully incremented ad watched for UserCategoryAttempt {self.id}")
                else:
                    logger.warning(f"Failed to increment ad watched for UserCategoryAttempt {self.id}")
        except Exception as e:
            logger.error(f"Error incrementing ad watched for UserCategoryAttempt {self.id}: {e}")
            # Fallback to regular increment
            try:
                self.ad_watched_count += 1
                self.save()
                logger.info(f"Fallback ad watched increment successful for UserCategoryAttempt {self.id}")
            except Exception as fallback_e:
                logger.error(f"Fallback ad watched increment also failed for UserCategoryAttempt {self.id}: {fallback_e}")

    def increment_ad_watched_safe(self):
        """Safely increment ad watched count with atomic operation"""
        try:
            with transaction.atomic():
                # Refresh the record to get latest values
                self.refresh_from_db()

                # Update with F() expressions for atomic operation
                updated = self.__class__.objects.filter(id=self.id).update(
                    ad_watched_count=models.F('ad_watched_count') + 1
                )

                if updated:
                    # Refresh to get updated values
                    self.refresh_from_db()
                    logger.info(f"Successfully incremented ad watched (safe) for UserCategoryAttempt {self.id}")
                else:
                    logger.warning(f"Failed to increment ad watched (safe) for UserCategoryAttempt {self.id}")
                    raise Exception("Update operation failed")

        except Exception as e:
            logger.error(f"Error in increment_ad_watched_safe for UserCategoryAttempt {self.id}: {e}")
            raise