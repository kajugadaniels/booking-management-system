from base.models import *
from partner.forms import *
from django.contrib import messages
from django.shortcuts import render, redirect
from django.contrib.auth import login, logout
from partner.decorators import partner_required
from partner.models import Partner as PartnerUser
from django.core.exceptions import PermissionDenied

def getRegister(request):
    """
    Handle GET & POST for partner signup.
    On success: toastr success + redirect to login.
    """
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

    context = {
        'form': form,
        'settings': site_settings
    }

    return render(request, 'partners/pages/auth/register.html', context)

def getLogin(request):
    """
    Handle GET & POST for partner login.
    On success: welcome message + redirect to role-based dashboard.
    """
    # 1) If already logged in as a partner, send straight to their dashboard
    if request.user.is_authenticated and isinstance(request.user, PartnerUser):
        if request.user.role == 'hotel':
            return redirect('hotelPartner:dashboard')
        elif request.user.role == 'car_owner':
            return redirect('carPartner:dashboard')
        else:
            return redirect('base:home')

    site_settings = Setting.objects.first()
    if request.method == 'POST':
        form = PartnerLoginForm(request.POST)
        if form.is_valid():
            partner = form.cleaned_data['partner']
            login(request, partner, backend='partner.backends.PartnerBackend')
            messages.success(request, f"Welcome back, {partner.name}!")
            if partner.role == 'hotel':
                return redirect('hotelPartner:dashboard')
            return redirect('carPartner:dashboard')
        else:
            # print errors to console for debugging
            print("🔴 Partner login form errors:", form.errors)
            messages.error(request, "Login failed. Please check your credentials.")
    else:
        form = PartnerLoginForm()

    return render(request, 'partners/pages/auth/login.html', {
        'form': form,
        'settings': site_settings
    })

@partner_required
def logoutUser(request):
    """
    Log the partner out and toastr-notify.
    """
    logout(request)
    messages.success(request, "You have been logged out successfully.")
    return redirect('partners:getLogin')

@partner_required
def editProfile(request):
    """
    Allow logged-in partner to update their profile info (excluding role).
    """
    partner = request.user

    if request.method == 'POST':
        form = PartnerProfileEditForm(request.POST, request.FILES, instance=partner)
        if form.is_valid():
            form.save()
            messages.success(request, "Profile updated successfully.")
            return redirect('partners:editProfile')
        else:
            messages.error(request, "Please correct the errors below.")
    else:
        form = PartnerProfileEditForm(instance=partner)

    context = {
        'form': form
    }

    return render(request, 'partners/pages/profile/edit.html', context)

@partner_required
def changePassword(request):
    """
    Allow partner to change their password securely.
    """
    partner = request.user

    if request.method == 'POST':
        form = PartnerChangePasswordForm(request.POST, partner=partner)
        if form.is_valid():
            partner.set_password(form.cleaned_data['new_password'])
            partner.save()
            messages.success(request, "Password changed successfully. Please log in again.")
            logout(request)
            return redirect('partners:getLogin')
        else:
            messages.error(request, "Please fix the errors below.")
    else:
        form = PartnerChangePasswordForm(partner=partner)

    context = {
        'form': form
    }

    return render(request, 'partners/pages/profile/change_password.html', context)

def permission_denied_view(request, exception=None):
    """
    Rendered whenever PermissionDenied is raised.
    """
    return render(request, 'partners/pages/403.html', status=403)

def forgetPassword(request):
    context = {

    }

    return render(request, 'partners/pages/auth/forget-password.html', context)

def resetPassword(request):
    context = {
        
    }

    return render(request, 'partners/pages/auth/reset-password.html', context)