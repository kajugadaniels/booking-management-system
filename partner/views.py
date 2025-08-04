from base.models import *
from partner.forms import *
from django.contrib import messages
from django.shortcuts import render, redirect
from django.contrib.auth import login, logout
from partner.decorators import partner_required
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
    On success: toastr welcome + redirect to role-based dashboard.
    """
    site_settings = Setting.objects.first()
    if request.method == 'POST':
        form = PartnerLoginForm(request.POST)
        if form.is_valid():
            partner = form.cleaned_data['partner']
            login(request, partner, backend='partner.backends.PartnerBackend')
            messages.success(request, f"Welcome back, {partner.name}!")
            # Redirect based on partner role
            if partner.role == 'hotel':
                return redirect('hotelPartner:dashboard')
            elif partner.role == 'car_owner':
                return redirect('carPartner:dashboard')
            # Fallback if somehow no role matched
            return redirect('base:home')
        else:
            print("🔴 Partner login form errors:", form.errors.as_json())
            messages.error(request, "Login failed. Check the console for details.")
    else:
        form = PartnerLoginForm()

    context = {
        'form': form,
        'settings': site_settings
    }

    return render(request, 'partners/pages/auth/login.html', context)

@partner_required
def logoutUser(request):
    """
    Log the partner out and toastr-notify.
    """
    logout(request)
    messages.success(request, "You have been logged out successfully.")
    return redirect('partners:getLogin')

def permission_denied_view(request, exception=None):
    """
    Rendered whenever PermissionDenied is raised.
    """
    return render(request, 'partners/pages/403.html', status=403)