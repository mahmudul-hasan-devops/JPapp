# seo/sitemaps.py
from django.contrib.sitemaps import Sitemap
from django.urls import reverse
from django.utils import timezone
from django.db.models import Count, Q, Max, F
from django.core.cache import cache
from datetime import timedelta

from categories.models import Category
from questions.models import Question
from contests.models import Contest
from users.models import CustomUser


class BaseSitemap(Sitemap):
    """Base sitemap with caching support"""
    protocol = 'https'  # Change to 'http' for development
    cache_timeout = 3600  # 1 hour cache

    def get_urls(self, page=1, site=None, protocol=None):
        """Override to add caching"""
        cache_key = f'sitemap_{self.__class__.__name__}_{page}'
        urls = cache.get(cache_key)

        if urls is None:
            urls = super().get_urls(page=page, site=site, protocol=protocol)
            cache.set(cache_key, urls, self.cache_timeout)

        return urls


class StaticPagesSitemap(BaseSitemap):
    """
    Sitemap for static pages.
    Highest priority pages that rarely change.
    """
    priority = 1.0
    changefreq = 'daily'
    cache_timeout = 86400  # 24 hours

    def items(self):
        return [
            {'url': 'home', 'priority': 1.0, 'changefreq': 'daily'},
            {'url': 'pricing', 'priority': 0.9, 'changefreq': 'weekly'},
            {'url': 'category_overview', 'priority': 0.9, 'changefreq': 'daily'},
            {'url': 'subscription_plans', 'priority': 0.9, 'changefreq': 'weekly'},
            {'url': 'contest_list', 'priority': 0.9, 'changefreq': 'daily'},
            {'url': 'about_us', 'priority': 0.8, 'changefreq': 'monthly'},
            {'url': 'coin_packages', 'priority': 0.8, 'changefreq': 'weekly'},
            {'url': 'demo_test', 'priority': 0.8, 'changefreq': 'weekly'},
            {'url': 'contact_us', 'priority': 0.7, 'changefreq': 'monthly'},
            {'url': 'faq', 'priority': 0.7, 'changefreq': 'monthly'},
            {'url': 'leaderboard', 'priority': 0.7, 'changefreq': 'daily'},
        ]

    def location(self, item):
        return reverse(item['url'])

    def priority(self, item):
        return item.get('priority', 0.8)

    def changefreq(self, item):
        return item.get('changefreq', 'weekly')

    def lastmod(self, item):
        return timezone.now()


class CategorySitemap(BaseSitemap):
    """
    Sitemap for category listing and detail pages.
    Very high priority as they're main navigation points.
    """
    cache_timeout = 3600  # 1 hour

    def items(self):
        return Category.objects.filter(
            is_active=True
        ).select_related('parent').annotate(
            question_count=Count('questions', filter=Q(questions__is_active=True))
        ).order_by('-question_count', '-updated_at')

    def lastmod(self, obj):
        # Use the category's own updated_at field
        return obj.updated_at

    def changefreq(self, obj):
        if obj.question_count > 100:
            return 'daily'
        elif obj.question_count > 20:
            return 'weekly'
        else:
            return 'monthly'

    def priority(self, obj):
        if obj.question_count >= 500:
            return 1.0
        elif obj.question_count >= 200:
            return 0.9
        elif obj.question_count >= 50:
            return 0.8
        elif obj.question_count >= 10:
            return 0.7
        else:
            return 0.6

    def location(self, obj):
        return obj.get_absolute_url()


class CategoryModesSitemap(BaseSitemap):
    """
    Sitemap for category practice modes (Read Mode, Judge Me).
    """
    cache_timeout = 3600

    def items(self):
        categories = Category.objects.filter(
            is_active=True
        ).select_related('parent').annotate(
            question_count=Count('questions', filter=Q(questions__is_active=True))
        ).order_by('-question_count')

        modes = []
        for category in categories:
            modes.extend([
                {
                    'category': category,
                    'mode': 'read',
                    'url_name': 'category_read_mode',
                    'priority': 0.7 if category.question_count > 50 else 0.6
                },
                {
                    'category': category,
                    'mode': 'judge',
                    'url_name': 'category_judge_me_mode',
                    'priority': 0.7 if category.question_count > 50 else 0.6
                }
            ])

        return modes

    def lastmod(self, obj):
        return obj['category'].updated_at

    def changefreq(self, obj):
        if obj['category'].question_count > 100:
            return 'daily'
        else:
            return 'weekly'

    def priority(self, obj):
        return obj['priority']

    def location(self, obj):
        return reverse(obj['url_name'], args=[obj['category'].slug])


class QuestionSitemap(BaseSitemap):
    """
    Sitemap for individual questions.
    Only recent, popular questions.
    """
    cache_timeout = 7200
    limit = 5000

    def items(self):
        sixty_days_ago = timezone.now() - timedelta(days=60)

        return Question.objects.filter(
            is_active=True,
            created_at__gte=sixty_days_ago
        ).select_related('created_by').annotate(
            answer_count=Count('user_answers')
        ).order_by('-answer_count', '-created_at')[:self.limit]

    def lastmod(self, obj):
        # Use question's updated_at field
        return obj.updated_at

    def changefreq(self, obj):
        if obj.answer_count > 100:
            return 'daily'
        elif obj.answer_count > 20:
            return 'weekly'
        else:
            return 'monthly'

    def priority(self, obj):
        if obj.answer_count > 100:
            return 0.7
        elif obj.answer_count > 50:
            return 0.6
        else:
            return 0.5

    def location(self, obj):
        return reverse('question_detail', args=[obj.id])


class ContestSitemap(BaseSitemap):
    """
    Sitemap for contests.
    """
    cache_timeout = 1800

    def items(self):
        thirty_days_ago = timezone.now() - timedelta(days=30)

        return Contest.objects.filter(
            is_active=True,
            end_time__gte=thirty_days_ago
        ).select_related('category', 'created_by').annotate(
            participant_count=Count('participations')
        ).order_by('-start_time')[:200]

    def lastmod(self, obj):
        # Use contest's created_at field
        return obj.created_at

    def changefreq(self, obj):
        status = obj.get_status()
        if status == 'ongoing':
            return 'hourly'
        elif status == 'upcoming':
            return 'daily'
        else:
            return 'monthly'

    def priority(self, obj):
        status = obj.get_status()
        participant_count = obj.participant_count

        if status == 'ongoing':
            return 0.95
        elif status == 'upcoming':
            return 0.9
        elif status == 'completed' and participant_count >= 100:
            return 0.7
        else:
            return 0.5

    def location(self, obj):
        return reverse('contest_detail', args=[obj.slug])


class ContestLeaderboardSitemap(BaseSitemap):
    """
    Sitemap for contest leaderboards.
    """
    cache_timeout = 7200

    def items(self):
        return Contest.objects.filter(
            is_active=True,
            end_time__lt=timezone.now()
        ).annotate(
            participant_count=Count('participations')
        ).filter(
            participant_count__gte=10
        ).order_by('-end_time')[:100]

    def lastmod(self, obj):
        return obj.end_time

    def changefreq(self, obj):
        return 'monthly'

    def priority(self, obj):
        if obj.participant_count >= 100:
            return 0.7
        elif obj.participant_count >= 50:
            return 0.6
        else:
            return 0.5

    def location(self, obj):
        return reverse('contest_leaderboard', args=[obj.slug])


class UserProfileSitemap(BaseSitemap):
    """
    Sitemap for public user profiles.
    """
    cache_timeout = 86400
    limit = 500

    def items(self):
        return CustomUser.objects.filter(
            is_active=True,
            total_questions_attempted__gte=100,
            total_contest_wins__gte=1
        ).order_by(
            '-total_contest_wins',
            '-total_correct_answers'
        )[:self.limit]

    def lastmod(self, obj):
        # Use last_modified field from CustomUser model
        return obj.last_modified

    def changefreq(self, obj):
        if obj.total_contest_wins >= 5:
            return 'weekly'
        else:
            return 'monthly'

    def priority(self, obj):
        if obj.total_contest_wins >= 10:
            return 0.6
        elif obj.total_contest_wins >= 5:
            return 0.5
        else:
            return 0.4

    def location(self, obj):
        return reverse('user_detail', args=[obj.id])


class PracticeModeSitemap(BaseSitemap):
    """
    Sitemap for practice mode pages.
    """
    cache_timeout = 86400

    def items(self):
        return [
            {'url': 'practice_home', 'priority': 0.7, 'changefreq': 'weekly'},
            {'url': 'one_vs_one_home', 'priority': 0.7, 'changefreq': 'weekly'},
            {'url': 'model_test_list', 'priority': 0.8, 'changefreq': 'weekly'},
        ]

    def location(self, item):
        return reverse(item['url'])

    def priority(self, item):
        return item['priority']

    def changefreq(self, item):
        return item['changefreq']

    def lastmod(self, item):
        return timezone.now()


class AnalyticsSitemap(BaseSitemap):
    """
    Sitemap for analytics pages.
    """
    cache_timeout = 86400

    def items(self):
        return [
            {'url': 'analytics_dashboard', 'priority': 0.5, 'changefreq': 'weekly'},
            {'url': 'performance_by_category', 'priority': 0.5, 'changefreq': 'weekly'},
        ]

    def location(self, item):
        return reverse(item['url'])

    def priority(self, item):
        return item['priority']

    def changefreq(self, item):
        return item['changefreq']

    def lastmod(self, item):
        return timezone.now()


class ResumeBuilderSitemap(BaseSitemap):
    """
    Sitemap for resume builder pages.
    """
    cache_timeout = 86400

    def items(self):
        return [
            {'url': 'resume_dashboard', 'priority': 0.6, 'changefreq': 'weekly'},
            {'url': 'template_gallery', 'kwargs': {'doc_type': 'resume'}, 'priority': 0.6, 'changefreq': 'monthly'},
            {'url': 'template_gallery', 'kwargs': {'doc_type': 'cover_letter'}, 'priority': 0.6, 'changefreq': 'monthly'},
        ]

    def location(self, item):
        kwargs = item.get('kwargs', {})
        return reverse(item['url'], kwargs=kwargs)

    def priority(self, item):
        return item['priority']

    def changefreq(self, item):
        return item['changefreq']

    def lastmod(self, item):
        return timezone.now()


class SubscriptionSitemap(BaseSitemap):
    """
    Sitemap for subscription pages.
    """
    cache_timeout = 86400

    def items(self):
        return [
            {'url': 'wallet', 'priority': 0.7, 'changefreq': 'weekly'},
            {'url': 'manual_deposit', 'priority': 0.6, 'changefreq': 'monthly'},
        ]

    def location(self, item):
        return reverse(item['url'])

    def priority(self, item):
        return item['priority']

    def changefreq(self, item):
        return item['changefreq']

    def lastmod(self, item):
        return timezone.now()


# Organized sitemap configuration
sitemaps = {
    'static': StaticPagesSitemap(),
    'categories': CategorySitemap(),
    'category-modes': CategoryModesSitemap(),
    'questions': QuestionSitemap(),
    'contests': ContestSitemap(),
    'contest-leaderboards': ContestLeaderboardSitemap(),
    'user-profiles': UserProfileSitemap,
    'practice': PracticeModeSitemap(),
    'analytics': AnalyticsSitemap(),
    'resume': ResumeBuilderSitemap(),
    'subscriptions': SubscriptionSitemap(),
}
