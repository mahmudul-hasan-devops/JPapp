# resume_builder/models.py
from django.db import models
from django.contrib.auth import get_user_model
import uuid

User = get_user_model()

class Template(models.Model):
    """Resume/cover letter template"""
    TYPE_CHOICES = (
        ('resume', 'Resume'),
        ('cover_letter', 'Cover Letter'),
    )

    name = models.CharField(max_length=100)
    description = models.TextField()
    template_type = models.CharField(max_length=20, choices=TYPE_CHOICES)
    html_template = models.TextField()  # HTML structure of the template
    css_template = models.TextField()  # CSS for the template
    preview_image = models.ImageField(upload_to='template_previews/')

    # Access control
    is_premium = models.BooleanField(default=False)
    coin_cost = models.PositiveIntegerField(default=0)  # Cost in coins for non-subscribers

    # Metadata
    created_at = models.DateTimeField(auto_now_add=True)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.name} ({self.get_template_type_display()})"

class Resume(models.Model):
    """User resume"""
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='resumes')
    template = models.ForeignKey(Template, on_delete=models.CASCADE)
    title = models.CharField(max_length=100)
    uuid = models.UUIDField(default=uuid.uuid4, editable=False, unique=True)

    # Basic info
    full_name = models.CharField(max_length=100)
    email = models.EmailField()
    phone_number = models.CharField(max_length=20)
    address = models.TextField(blank=True)
    website = models.URLField(blank=True)

    # Professional info
    objective = models.TextField(blank=True)

    # JSON fields for complex structures
    education = models.JSONField(default=list)  # [{"degree": "...", "institution": "...", "year": "...", "description": "..."}]
    experience = models.JSONField(default=list)  # [{"title": "...", "company": "...", "start_date": "...", "end_date": "...", "description": "..."}]
    skills = models.JSONField(default=list)  # ["Skill 1", "Skill 2", ...]
    certifications = models.JSONField(default=list)  # [{"name": "...", "issuer": "...", "date": "..."}]
    projects = models.JSONField(default=list)  # [{"name": "...", "description": "...", "url": "..."}]
    languages = models.JSONField(default=list)  # [{"language": "...", "proficiency": "..."}]

    # Custom sections
    additional_sections = models.JSONField(default=dict)  # {"Section Name": {"items": [...]}}

    # Generated content
    html_content = models.TextField()  # Generated HTML content

    # Metadata
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.title} - {self.user.username}"

    class Meta:
        ordering = ['-updated_at']

class CoverLetter(models.Model):
    """User cover letter"""
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='cover_letters')
    template = models.ForeignKey(Template, on_delete=models.CASCADE)
    title = models.CharField(max_length=100)
    uuid = models.UUIDField(default=uuid.uuid4, editable=False, unique=True)

    # Content
    recipient_name = models.CharField(max_length=100, blank=True)
    recipient_title = models.CharField(max_length=100, blank=True)
    company_name = models.CharField(max_length=100, blank=True)
    company_address = models.TextField(blank=True)
    greeting = models.CharField(max_length=100, default='Dear Hiring Manager')

    # Paragraphs
    introduction = models.TextField()
    body = models.TextField()
    closing = models.TextField()

    # Signature
    signature = models.CharField(max_length=100, default='Sincerely')

    # Generated content
    html_content = models.TextField()  # Generated HTML content

    # Metadata
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.title} - {self.user.username}"

    class Meta:
        ordering = ['-updated_at']