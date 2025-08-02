from base.models import *
from partner.forms import *
from partner.models import *
from django.conf import settings
from django.contrib import messages
from partner.utils import make_partner_token
from django.shortcuts import render, redirect
from partner.decorators import partner_required

def getRegister(request):
    """
    Handle GET & POST for partner signup.
    On successful POST, create a Partner and redirect to login with a success toast.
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

    return render(request, 'partners/pages/auth/register.html', {
        'form': form,
        'settings': site_settings,
    })


def getLogin(request):
    """
    Handle GET & POST for partner login.
    On POST, issue a JWT cookie and redirect to role-specific dashboard.
    """
    site_settings = Setting.objects.first()

    if request.method == 'POST':
        form = PartnerLoginForm(request.POST)
        if form.is_valid():
            partner = form.cleaned_data['partner']
            # Create JWT token and set it in an HttpOnly cookie
            token = make_partner_token(partner)
            redirect_to = 'hotelPartner:dashboard' if partner.role == 'hotel' else 'carPartner:dashboard'
            response = redirect(redirect_to)
            response.set_cookie(
                'partner_token',
                token,
                httponly=True,
                samesite='Lax',
                max_age=settings.PARTNER_JWT_EXPIRATION
            )
            messages.success(request, f"Welcome back, {partner.name}!")
            return response
        else:
            messages.error(request, "Login failed. Please check your credentials.")
    else:
        form = PartnerLoginForm()

    return render(request, 'partners/pages/auth/login.html', {
        'form': form,
        'settings': site_settings,
    })


@partner_required
def logoutUser(request):
    """
    Clear the partner JWT cookie and redirect to login with a success toast.
    """
    response = redirect('partners:getLogin')
    response.delete_cookie('partner_token')
    messages.success(request, "You have been logged out successfully.")
    return response


def permission_denied_view(request, exception=None):
    """
    Render a custom 403 page when permission is denied.
    """
    return render(request, 'partners/pages/403.html', status=403)
