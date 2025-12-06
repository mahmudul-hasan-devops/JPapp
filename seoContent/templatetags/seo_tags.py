# seo/templatetags/seo_tags.py
from django import template
from django.utils.safestring import mark_safe
from django.contrib.contenttypes.models import ContentType
import json

from seoContent.models import SEOMetadata

register = template.Library()


@register.simple_tag(takes_context=True)
def render_meta_tags(context, obj=None):
    """Render all meta tags for the current page"""
    request = context.get('request')

    # Try to get SEO metadata for the object
    seo_meta = None
    if obj:
        content_type = ContentType.objects.get_for_model(obj)
        try:
            seo_meta = SEOMetadata.objects.get(content_type=content_type, object_id=obj.id)
        except SEOMetadata.DoesNotExist:
            pass

    # Build meta tags
    tags = []

    # Basic meta tags
    if seo_meta:
        tags.append(f'<title>{seo_meta.meta_title}</title>')
        tags.append(f'<meta name="description" content="{seo_meta.meta_description}">')
        if seo_meta.meta_keywords:
            tags.append(f'<meta name="keywords" content="{seo_meta.meta_keywords}">')

        # Robots meta
        robots_content = []
        if seo_meta.noindex:
            robots_content.append('noindex')
        else:
            robots_content.append('index')

        if seo_meta.nofollow:
            robots_content.append('nofollow')
        else:
            robots_content.append('follow')

        tags.append(f'<meta name="robots" content="{", ".join(robots_content)}">')

        # Canonical URL
        if seo_meta.canonical_url:
            tags.append(f'<link rel="canonical" href="{seo_meta.canonical_url}">')
        else:
            canonical = request.build_absolute_uri(request.path)
            tags.append(f'<link rel="canonical" href="{canonical}">')

        # Open Graph tags
        og_title = seo_meta.og_title or seo_meta.meta_title
        og_description = seo_meta.og_description or seo_meta.meta_description

        tags.append(f'<meta property="og:title" content="{og_title}">')
        tags.append(f'<meta property="og:description" content="{og_description}">')
        tags.append(f'<meta property="og:type" content="{seo_meta.og_type}">')
        tags.append(f'<meta property="og:url" content="{request.build_absolute_uri()}">')

        if seo_meta.og_image:
            og_image_url = request.build_absolute_uri(seo_meta.og_image.url)
            tags.append(f'<meta property="og:image" content="{og_image_url}">')

        # Twitter Card tags
        twitter_title = seo_meta.twitter_title or og_title
        twitter_description = seo_meta.twitter_description or og_description

        tags.append(f'<meta name="twitter:card" content="{seo_meta.twitter_card}">')
        tags.append(f'<meta name="twitter:title" content="{twitter_title}">')
        tags.append(f'<meta name="twitter:description" content="{twitter_description}">')

        if seo_meta.twitter_image:
            twitter_image_url = request.build_absolute_uri(seo_meta.twitter_image.url)
            tags.append(f'<meta name="twitter:image" content="{twitter_image_url}">')
    else:
        # Default meta tags
        site_name = context.get('site_name', 'MCQ Learning Platform')
        tags.append(f'<title>{site_name}</title>')
        tags.append(f'<meta name="description" content="Comprehensive MCQ learning platform for exam preparation">')
        tags.append(f'<link rel="canonical" href="{request.build_absolute_uri(request.path)}">')

    return mark_safe('\n'.join(tags))


@register.simple_tag(takes_context=True)
def render_structured_data(context, obj=None):
    """Render JSON-LD structured data"""
    if not obj:
        return ''

    content_type = ContentType.objects.get_for_model(obj)
    try:
        seo_meta = SEOMetadata.objects.get(content_type=content_type, object_id=obj.id)
        if seo_meta.structured_data:
            json_ld = json.dumps(seo_meta.structured_data, indent=2)
            return mark_safe(f'<script type="application/ld+json">\n{json_ld}\n</script>')
    except SEOMetadata.DoesNotExist:
        pass

    return ''


@register.simple_tag
def breadcrumb_schema(items):
    """Generate breadcrumb schema markup"""
    if not items:
        return ''

    schema = {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": []
    }

    for index, item in enumerate(items, start=1):
        schema["itemListElement"].append({
            "@type": "ListItem",
            "position": index,
            "name": item['name'],
            "item": item['url']
        })

    json_ld = json.dumps(schema, indent=2)
    return mark_safe(f'<script type="application/ld+json">\n{json_ld}\n</script>')


@register.simple_tag(takes_context=True)
def generate_question_schema(context, question):
    """Generate schema for Question objects"""
    schema = {
        "@context": "https://schema.org",
        "@type": "Question",
        "name": question.question_text[:100],
        "text": question.question_text,
        "dateCreated": question.created_at.isoformat(),
        "author": {
            "@type": "Person",
            "name": question.created_by.username if question.created_by else "Admin"
        }
    }

    # Add answer options
    if question.options.exists():
        schema["suggestedAnswer"] = []
        correct_options = question.correct_options()

        for option in question.options.all():
            answer = {
                "@type": "Answer",
                "text": option.option_text
            }

            if option.id in correct_options:
                schema["acceptedAnswer"] = answer
            else:
                schema["suggestedAnswer"].append(answer)

    json_ld = json.dumps(schema, indent=2)
    return mark_safe(f'<script type="application/ld+json">\n{json_ld}\n</script>')


@register.simple_tag(takes_context=True)
def generate_contest_schema(context, contest):
    """Generate schema for Contest objects"""
    schema = {
        "@context": "https://schema.org",
        "@type": "Event",
        "name": contest.title,
        "description": contest.description,
        "startDate": contest.start_time.isoformat(),
        "endDate": contest.end_time.isoformat(),
        "eventStatus": "https://schema.org/EventScheduled",
        "eventAttendanceMode": "https://schema.org/OnlineEventAttendanceMode",
        "location": {
            "@type": "VirtualLocation",
            "url": context['request'].build_absolute_uri(contest.get_absolute_url())
        }
    }

    if contest.entry_fee_coins > 0:
        schema["offers"] = {
            "@type": "Offer",
            "price": contest.entry_fee_coins,
            "priceCurrency": "COINS"
        }

    json_ld = json.dumps(schema, indent=2)
    return mark_safe(f'<script type="application/ld+json">\n{json_ld}\n</script>')
