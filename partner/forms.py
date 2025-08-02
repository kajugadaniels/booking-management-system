from django import forms
from partner.models import *
from django.contrib.auth import authenticate
from django.core.exceptions import ValidationError

class PartnerRegistrationForm(forms.ModelForm):
    """Register a new Partner, with password confirmation."""
    password = forms.CharField(
        widget=forms.PasswordInput(attrs={'placeholder': 'Enter password'}),
        min_length=8,
        label="Password"
    )
    confirm_password = forms.CharField(
        widget=forms.PasswordInput(attrs={'placeholder': 'Confirm password'}),
        label="Confirm Password"
    )

    class Meta:
        model = Partner
        fields = ['name', 'email', 'phone_number', 'logo', 'password', 'confirm_password']
        widgets = {
            'name': forms.TextInput(attrs={'placeholder': 'Company Name'}),
            'email': forms.EmailInput(attrs={'placeholder': 'Email Address'}),
            'phone_number': forms.TextInput(attrs={'placeholder': 'Phone Number'}),
        }

    def clean_email(self):
        email = self.cleaned_data['email']
        if Partner.objects.filter(email=email).exists():
            raise ValidationError("This email is already registered.")
        return email

    def clean_phone_number(self):
        phone = self.cleaned_data['phone_number']
        if Partner.objects.filter(phone_number=phone).exists():
            raise ValidationError("This phone number is already registered.")
        return phone

    def clean(self):
        cleaned = super().clean()
        pwd = cleaned.get("password")
        cpwd = cleaned.get("confirm_password")
        if pwd and cpwd and pwd != cpwd:
            self.add_error('confirm_password', "Passwords do not match.")
        return cleaned