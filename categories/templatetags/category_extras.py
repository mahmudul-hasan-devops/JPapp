from django import template
from questions.models import Question

register = template.Library()

@register.simple_tag
def get_category_question_count(category):
    """
    Get total question count for a category including all its subcategories
    """
    # Get the category and all its descendants
    categories = category.get_descendants(include_self=True)

    # Count questions in all these categories
    total_questions = Question.objects.filter(
        categories__in=categories,
        is_active=True
    ).distinct().count()

    return total_questions

@register.simple_tag
def get_category_direct_question_count(category):
    """
    Get direct question count for a category (not including subcategories)
    """
    return Question.objects.filter(
        categories=category,
        is_active=True
    ).count()

@register.simple_tag
def get_subcategory_question_count(category):
    """
    Get question count from subcategories only (excluding direct questions)
    """
    # Get all descendants (subcategories)
    subcategories = category.get_descendants()

    # Count questions in subcategories only
    subcategory_questions = Question.objects.filter(
        categories__in=subcategories,
        is_active=True
    ).distinct().count()

    return subcategory_questions