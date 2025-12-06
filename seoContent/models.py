# seo/models.py
from django.db import models
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
import json

class SEOMetadata(models.Model):
    """SEO metadata for any model"""
    # Generic foreign key to attach to any model
    content_type = models.ForeignKey(ContentType, on_delete=models.CASCADE)
    object_id = models.PositiveIntegerField()
    content_object = GenericForeignKey('content_type', 'object_id')

    # Meta tags
    meta_title = models.CharField(max_length=70, help_text="Recommended: 50-60 characters")
    meta_description = models.CharField(max_length=160, help_text="Recommended: 150-160 characters")
    meta_keywords = models.CharField(max_length=255, blank=True)

    # Open Graph tags
    og_title = models.CharField(max_length=100, blank=True)
    og_description = models.CharField(max_length=200, blank=True)
    og_image = models.ImageField(upload_to='seo/og_images/', blank=True, null=True)
    og_type = models.CharField(max_length=50, default='website')

    # Twitter Card tags
    twitter_card = models.CharField(max_length=50, default='summary_large_image')
    twitter_title = models.CharField(max_length=100, blank=True)
    twitter_description = models.CharField(max_length=200, blank=True)
    twitter_image = models.ImageField(upload_to='seo/twitter_images/', blank=True, null=True)

    # Structured data (JSON-LD)
    structured_data = models.JSONField(default=dict, blank=True)

    # Canonical URL
    canonical_url = models.URLField(blank=True)

    # Indexing control
    noindex = models.BooleanField(default=False, help_text="Prevent search engines from indexing")
    nofollow = models.BooleanField(default=False, help_text="Prevent search engines from following links")

    # Timestamps
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('content_type', 'object_id')
        verbose_name = 'SEO Metadata'
        verbose_name_plural = 'SEO Metadata'

    def __str__(self):
        return f"SEO for {self.content_object}"

    def get_structured_data_json(self):
        """Return structured data as JSON string"""
        if self.structured_data:
            return json.dumps(self.structured_data)
        return None


class SitemapConfiguration(models.Model):
    """Configuration for sitemap generation"""
    CHANGE_FREQ_CHOICES = (
        ('always', 'Always'),
        ('hourly', 'Hourly'),
        ('daily', 'Daily'),
        ('weekly', 'Weekly'),
        ('monthly', 'Monthly'),
        ('yearly', 'Yearly'),
        ('never', 'Never'),
    )

    name = models.CharField(max_length=100, unique=True)
    content_type = models.ForeignKey(ContentType, on_delete=models.CASCADE)

    # Sitemap settings
    is_enabled = models.BooleanField(default=True)
    change_frequency = models.CharField(max_length=20, choices=CHANGE_FREQ_CHOICES, default='weekly')
    priority = models.DecimalField(max_digits=2, decimal_places=1, default=0.5,
                                   help_text="Priority from 0.0 to 1.0")

    # URL pattern
    url_pattern_name = models.CharField(max_length=100, help_text="URL pattern name for reverse()")

    # Filtering
    filter_field = models.CharField(max_length=100, blank=True, help_text="Field to filter active items (e.g., 'is_active')")
    filter_value = models.CharField(max_length=100, default='True', help_text="Value for the filter field")

    # Limits
    items_per_sitemap = models.PositiveIntegerField(default=5000, help_text="Max items per sitemap file")

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-priority', 'name']

    def __str__(self):
        return self.name


class RobotsConfiguration(models.Model):
    """Dynamic robots.txt configuration"""
    RULE_TYPE_CHOICES = (
        ('allow', 'Allow'),
        ('disallow', 'Disallow'),
    )

    user_agent = models.CharField(max_length=100, default='*')
    rule_type = models.CharField(max_length=10, choices=RULE_TYPE_CHOICES)
    path = models.CharField(max_length=255, help_text="Path to allow/disallow (e.g., /admin/)")

    is_active = models.BooleanField(default=True)
    order = models.PositiveIntegerField(default=0, help_text="Order of appearance in robots.txt")

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['order', 'user_agent']
        verbose_name = 'Robots.txt Rule'
        verbose_name_plural = 'Robots.txt Rules'

    def __str__(self):
        return f"{self.user_agent}: {self.rule_type} {self.path}"


class RedirectRule(models.Model):
    """301/302 redirects for SEO"""
    REDIRECT_TYPE_CHOICES = (
        (301, '301 Permanent'),
        (302, '302 Temporary'),
    )

    old_path = models.CharField(max_length=255, unique=True, help_text="Old URL path")
    new_path = models.CharField(max_length=255, help_text="New URL path or full URL")
    redirect_type = models.IntegerField(choices=REDIRECT_TYPE_CHOICES, default=301)

    is_active = models.BooleanField(default=True)
    hit_count = models.PositiveIntegerField(default=0, help_text="Number of times this redirect was used")

    created_at = models.DateTimeField(auto_now_add=True)
    last_used = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-hit_count']

    def __str__(self):
        return f"{self.old_path} -> {self.new_path} ({self.redirect_type})"


class SEOAnalytics(models.Model):
    """Track SEO-related analytics"""
    url = models.CharField(max_length=255, db_index=True)
    title = models.CharField(max_length=255)

    # Metrics
    page_views = models.PositiveIntegerField(default=0)
    unique_visitors = models.PositiveIntegerField(default=0)
    avg_time_on_page = models.DurationField(null=True, blank=True)
    bounce_rate = models.DecimalField(max_digits=5, decimal_places=2, default=0.0)

    # SEO metrics
    organic_traffic = models.PositiveIntegerField(default=0)
    keywords = models.JSONField(default=list, help_text="List of ranking keywords")

    date = models.DateField(auto_now_add=True, db_index=True)

    class Meta:
        unique_together = ('url', 'date')
        ordering = ['-date']
        verbose_name = 'SEO Analytics'
        verbose_name_plural = 'SEO Analytics'

    def __str__(self):
        return f"{self.url} - {self.date}"