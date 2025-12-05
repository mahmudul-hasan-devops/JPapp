# resume_builder/views.py
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse, JsonResponse
from django.template.loader import render_to_string
from django.utils import timezone
from django.utils.text import slugify
from django.contrib import messages
import json
import weasyprint

from .models import Template, Resume, CoverLetter
from subscriptions.models import Subscription

@login_required
def resume_dashboard(request):
    """Dashboard for resume/cover letter management"""
    # Get user's resumes and cover letters
    resumes = Resume.objects.filter(user=request.user).order_by('-updated_at')
    cover_letters = CoverLetter.objects.filter(user=request.user).order_by('-updated_at')

    # Check if user is a subscriber (for premium template access)
    is_subscriber = Subscription.objects.filter(
        user=request.user,
        is_active=True,
        expiry_date__gt=timezone.now()
    ).exists()

    context = {
        'resumes': resumes,
        'cover_letters': cover_letters,
        'is_subscriber': is_subscriber,
    }

    return render(request, 'resume_builder/dashboard.html', context)

@login_required
def template_gallery(request, doc_type='resume'):
    """Browse available templates"""
    # Get templates of specified type
    templates = Template.objects.filter(template_type=doc_type, is_active=True)

    # Check if user is a subscriber (for premium template access)
    is_subscriber = Subscription.objects.filter(
        user=request.user,
        is_active=True,
        expiry_date__gt=timezone.now()
    ).exists()

    context = {
        'templates': templates,
        'doc_type': doc_type,
        'is_subscriber': is_subscriber,
        'user_coins': request.user.wallet,
    }

    return render(request, 'resume_builder/template_gallery.html', context)

@login_required
def create_resume(request, template_id):
    """Create a new resume using selected template"""
    template = get_object_or_404(Template, id=template_id, template_type='resume')

    # Check template access (premium templates require subscription or coins)
    if template.is_premium:
        is_subscriber = Subscription.objects.filter(
            user=request.user,
            is_active=True,
            expiry_date__gt=timezone.now()
        ).exists()

        if not is_subscriber and request.user.wallet < template.coin_cost:
            messages.error(request, f'This premium template requires {template.coin_cost} coins. You have {request.user.wallet} coins.')
            return redirect('template_gallery', doc_type='resume')

    if request.method == 'POST':
        # Get form data
        data = json.loads(request.body)

        # Process template and generate HTML
        html_content = render_to_string('resume_builder/resume_template.html', {
            'template_html': template.html_template,
            'template_css': template.css_template,
            'data': data
        })

        # Create resume
        resume = Resume.objects.create(
            user=request.user,
            template=template,
            title=data.get('title', 'My Resume'),
            full_name=data.get('full_name', ''),
            email=data.get('email', ''),
            phone_number=data.get('phone_number', ''),
            address=data.get('address', ''),
            website=data.get('website', ''),
            objective=data.get('objective', ''),
            education=data.get('education', []),
            experience=data.get('experience', []),
            skills=data.get('skills', []),
            certifications=data.get('certifications', []),
            projects=data.get('projects', []),
            languages=data.get('languages', []),
            additional_sections=data.get('additional_sections', {}),
            html_content=html_content
        )

        # Deduct coins if needed
        if template.is_premium and not is_subscriber and template.coin_cost > 0:
            request.user.wallet -= template.coin_cost
            request.user.save()
            messages.info(request, f'{template.coin_cost} coins have been deducted for using this premium template.')

        return JsonResponse({'success': True, 'resume_id': resume.id})

    # Pre-fill form with user data
    initial_data = {
        'full_name': request.user.get_full_name(),
        'email': request.user.email,
        'phone_number': request.user.phone_number if hasattr(request.user, 'phone_number') else '',
    }

    context = {
        'template': template,
        'initial_data': initial_data,
    }

    return render(request, 'resume_builder/create_resume.html', context)

@login_required
def edit_resume(request, resume_id):
    """Edit an existing resume"""
    resume = get_object_or_404(Resume, id=resume_id, user=request.user)

    if request.method == 'POST':
        # Get form data
        data = json.loads(request.body)

        # Process template and generate HTML
        html_content = render_to_string('resume_builder/resume_template.html', {
            'template_html': resume.template.html_template,
            'template_css': resume.template.css_template,
            'data': data
        })

        # Update resume
        resume.title = data.get('title', resume.title)
        resume.full_name = data.get('full_name', resume.full_name)
        resume.email = data.get('email', resume.email)
        resume.phone_number = data.get('phone_number', resume.phone_number)
        resume.address = data.get('address', resume.address)
        resume.website = data.get('website', resume.website)
        resume.objective = data.get('objective', resume.objective)
        resume.education = data.get('education', resume.education)
        resume.experience = data.get('experience', resume.experience)
        resume.skills = data.get('skills', resume.skills)
        resume.certifications = data.get('certifications', resume.certifications)
        resume.projects = data.get('projects', resume.projects)
        resume.languages = data.get('languages', resume.languages)
        resume.additional_sections = data.get('additional_sections', resume.additional_sections)
        resume.html_content = html_content
        resume.save()

        return JsonResponse({'success': True})

    # Prepare resume data for editing
    resume_data = {
        'title': resume.title,
        'full_name': resume.full_name,
        'email': resume.email,
        'phone_number': resume.phone_number,
        'address': resume.address,
        'website': resume.website,
        'objective': resume.objective,
        'education': resume.education,
        'experience': resume.experience,
        'skills': resume.skills,
        'certifications': resume.certifications,
        'projects': resume.projects,
        'languages': resume.languages,
        'additional_sections': resume.additional_sections,
    }

    context = {
        'resume': resume,
        'resume_data': json.dumps(resume_data),
    }

    return render(request, 'resume_builder/edit_resume.html', context)

@login_required
def view_resume(request, uuid):
    """View a generated resume"""
    resume = get_object_or_404(Resume, uuid=uuid)

    # Allow viewing only if public or owner
    if resume.user != request.user:
        # Check if resume has been shared publicly (implement this if needed)
        pass

    context = {
        'resume': resume,
    }

    return render(request, 'resume_builder/view_resume.html', context)

@login_required
def download_resume_pdf(request, uuid):
    """Download resume as PDF"""
    resume = get_object_or_404(Resume, uuid=uuid)

    # Allow download only if owner
    if resume.user != request.user:
        messages.error(request, 'You do not have permission to download this resume.')
        return redirect('resume_dashboard')

    # Generate PDF
    pdf = weasyprint.HTML(string=resume.html_content).write_pdf()

    # Create response
    filename = f"{slugify(resume.title)}.pdf"
    response = HttpResponse(pdf, content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="{filename}"'

    return response

@login_required
def create_cover_letter(request, template_id):
    """Create a new cover letter using selected template"""
    template = get_object_or_404(Template, id=template_id, template_type='cover_letter')

    # Check template access (premium templates require subscription or coins)
    if template.is_premium:
        is_subscriber = Subscription.objects.filter(
            user=request.user,
            is_active=True,
            expiry_date__gt=timezone.now()
        ).exists()

        if not is_subscriber and request.user.wallet < template.coin_cost:
            messages.error(request, f'This premium template requires {template.coin_cost} coins. You have {request.user.wallet} coins.')
            return redirect('template_gallery', doc_type='cover_letter')

    if request.method == 'POST':
        # Get form data
        data = json.loads(request.body)

        # Process template and generate HTML
        html_content = render_to_string('resume_builder/cover_letter_template.html', {
            'template_html': template.html_template,
            'template_css': template.css_template,
            'data': data
        })

        # Create cover letter
        cover_letter = CoverLetter.objects.create(
            user=request.user,
            template=template,
            title=data.get('title', 'Cover Letter'),
            recipient_name=data.get('recipient_name', ''),
            recipient_title=data.get('recipient_title', ''),
            company_name=data.get('company_name', ''),
            company_address=data.get('company_address', ''),
            greeting=data.get('greeting', 'Dear Hiring Manager'),
            introduction=data.get('introduction', ''),
            body=data.get('body', ''),
            closing=data.get('closing', ''),
            signature=data.get('signature', 'Sincerely'),
            html_content=html_content
        )

        # Deduct coins if needed
        if template.is_premium and not is_subscriber and template.coin_cost > 0:
            request.user.wallet -= template.coin_cost
            request.user.save()
            messages.info(request, f'{template.coin_cost} coins have been deducted for using this premium template.')

        return JsonResponse({'success': True, 'cover_letter_id': cover_letter.id})

    # Pre-fill form with user data
    initial_data = {
        'name': request.user.get_full_name(),
    }

    context = {
        'template': template,
        'initial_data': initial_data,
    }

    return render(request, 'resume_builder/create_cover_letter.html', context)

@login_required
def delete_document(request, doc_type, doc_id):
    """Delete a resume or cover letter"""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'Invalid request method'})

    if doc_type == 'resume':
        document = get_object_or_404(Resume, id=doc_id, user=request.user)
    elif doc_type == 'cover_letter':
        document = get_object_or_404(CoverLetter, id=doc_id, user=request.user)
    else:
        return JsonResponse({'success': False, 'error': 'Invalid document type'})

    document.delete()
    return JsonResponse({'success': True})