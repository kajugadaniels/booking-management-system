from base.models import *
from partner.forms import *
from django.contrib import messages
from django.shortcuts import render, redirect
from django.contrib.auth import login, logout
from partner.models import Partner as PartnerUser
from django.core.exceptions import PermissionDenied
from django.contrib.auth.decorators import login_required


def getRegister(request):
    """
    Handle GET & POST for partner signup.
    """
    if request.user.is_authenticated:
        # Prevent logged-in users from registering again
        if isinstance(request.user, PartnerUser):
            return redirect('partner:dashboard')
        else:
            logout(request)
    site_settings = Setting.objects.first()
    if request.method == 'POST':
        form = PartnerRegistrationForm(request.POST, request.FILES)
        if form.is_valid():
            partner = form.save(commit=False)
            partner.set_password(form.cleaned_data['password'])
            partner.save()
            messages.success(request, "Partner account created successfully. Please log in.")
            return redirect('partners:getLogin')
        else:
            messages.error(request, "Please correct the errors below.")
    else:
        form = PartnerRegistrationForm()

    return render(request, 'partners/pages/auth/register.html', {
        'form': form,
        'settings': site_settings
    })


def getLogin(request):
    """
    Handle GET & POST for partner login.
    """
    if request.user.is_authenticated:
        if isinstance(request.user, PartnerUser):
            # Already logged in as Partner
            if request.user.role == 'hotel':
                return redirect('hotelPartner:dashboard')
            else:
                return redirect('carPartner:dashboard')
        else:
            logout(request)
    site_settings = Setting.objects.first()
    if request.method == 'POST':
        form = PartnerLoginForm(request.POST)
        if form.is_valid():
            partner = form.cleaned_data['partner']
            if not isinstance(partner, PartnerUser):
                messages.error(request, "Login failed.")
                return redirect('partners:getLogin')
            login(request, partner, backend='partner.backends.PartnerBackend')
            messages.success(request, f"Welcome back, {partner.name}!")
            # Redirect based on partner role
            if partner.role == 'hotel':
                return redirect('hotelPartner:dashboard')
            elif partner.role == 'car_owner':
                return redirect('carPartner:dashboard')
            return redirect('base:home')
        else:
            messages.error(request, "Login failed. Please check your credentials.")
    else:
        form = PartnerLoginForm()

    return render(request, 'partners/pages/auth/login.html', {
        'form': form,
        'settings': site_settings
    })


@login_required(login_url='partners:getLogin')
def logoutUser(request):
    # Ensure only PartnerUser can log out here
    if not isinstance(request.user, PartnerUser):
        logout(request)
        return redirect('partners:getLogin')
    logout(request)
    messages.success(request, "You have been logged out successfully.")
    return redirect('partners:getLogin')


def permission_denied_view(request, exception=None):
    return render(request, 'partners/pages/403.html', status=403)
