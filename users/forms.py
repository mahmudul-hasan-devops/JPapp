# users/forms.py
from django import forms
from django.contrib.auth.forms import UserCreationForm, UserChangeForm
from django.core.exceptions import ValidationError
from .models import CustomUser

class CustomUserCreationForm(UserCreationForm):
    class Meta:
        model = CustomUser
        fields = ('email', 'username', 'phone_number')

    def clean_phone_number(self):
        phone_number = self.cleaned_data.get('phone_number')
        if phone_number:
            # Check if the number is already in use
            if CustomUser.objects.filter(phone_number=phone_number).exists():
                raise ValidationError('This phone number is already registered.')
        return phone_number

class CustomUserChangeForm(UserChangeForm):
    class Meta:
        model = CustomUser
        fields = ('email', 'username', 'phone_number', 'profile_picture', 'bio')

class ProfileUpdateForm(forms.ModelForm):
    class Meta:
        model = CustomUser
        fields = ('username', 'email', 'phone_number', 'profile_picture', 'bio')

    def clean_phone_number(self):
        phone_number = self.cleaned_data.get('phone_number')
        user_id = self.instance.id
        if phone_number:
            # Check if the number is already in use by another user
            existing = CustomUser.objects.filter(phone_number=phone_number).exclude(id=user_id)
            if existing.exists():
                raise ValidationError('This phone number is already registered.')
        return phone_number