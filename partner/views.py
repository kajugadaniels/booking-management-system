import logging
from base.models import *
from partner.forms import *
from django.contrib import messages
from django.shortcuts import render, redirect
from django.contrib.auth import login, logout
from partner.decorators import partner_required
from django.core.exceptions import PermissionDenied

logger = logging.getLogger(__name__)

def getRegister(request):
    logger.debug("Entered getRegister view; method=%s", request.method)

    site_settings = Setting.objects.first()
    if request.method == 'POST':
        logger.debug("Registration POST data: %s", request.POST.dict())
        form = PartnerRegistrationForm(request.POST, request.FILES)
        if form.is_valid():
            partner = form.save(commit=False)
            logger.info("Creating new Partner: email=%s, role=%s", 
                        form.cleaned_data['email'], form.cleaned_data['role'])
            partner.set_password(form.cleaned_data['password'])
            partner.save()
            messages.success(request, "Partner account created successfully. Please log in.")
            return redirect('partners:getLogin')
        else:
            logger.warning("Registration form invalid: %s", form.errors.as_json())
            messages.error(request, "Please correct the errors below.")
            # Show detailed field errors as info messages
            for field, errors in form.errors.items():
                for error in errors:
                    messages.info(request, f"{field.capitalize()}: {error}")
    else:
        form = PartnerRegistrationForm()
        logger.debug("Rendering empty registration form")

    context = {
        'form': form,
        'settings': site_settings
    }

    return render(request, 'partners/pages/auth/register.html', context)

def getLogin(request):
    logger.debug("Entered getLogin view; method=%s", request.method)

    site_settings = Setting.objects.first()
    if request.method == 'POST':
        logger.debug("Login POST data: %s", request.POST.dict())
        form = PartnerLoginForm(request.POST)
        if form.is_valid():
            partner = form.cleaned_data['partner']
            logger.info("Partner authenticated: email=%s, role=%s", 
                        partner.email, partner.role)
            login(request, partner, backend='partner.backends.PartnerBackend')
            messages.success(request, f"Welcome back, {partner.name}!")
            # Redirect based on partner role
            if partner.role == 'hotel':
                return redirect('hotelPartner:dashboard')
            elif partner.role == 'car_owner':
                return redirect('carPartner:dashboard')
            else:
                logger.warning("Partner has unknown role: %s", partner.role)
                return redirect('base:home')
        else:
            logger.warning("Login failed; form errors=%s", form.errors.as_json())
            messages.error(request, "Login failed. Please check your credentials.")
            # Show detailed field errors as info messages
            for field, errors in form.errors.items():
                for error in errors:
                    messages.info(request, f"{field.capitalize()}: {error}")
    else:
        form = PartnerLoginForm()
        logger.debug("Rendering empty login form")

    context = {
        'form': form,
        'settings': site_settings
    }
    return render(request, 'partners/pages/auth/login.html', context)

@partner_required
def logoutUser(request):
    user_email = getattr(request.user, 'email', 'unknown')
    logger.info("Logout initiated by Partner: %s", user_email)
    logout(request)
    messages.success(request, "You have been logged out successfully.")
    return redirect('partners:getLogin')

def permission_denied_view(request, exception=None):
    """
    Rendered whenever PermissionDenied is raised.
    """
    return render(request, 'partners/pages/403.html', status=403)