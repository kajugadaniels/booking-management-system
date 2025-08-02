from base.models import *
from partner.forms import *
from django.contrib import messages
from django.contrib.auth import login, logout
from django.shortcuts import render, redirect
from django.contrib.auth.decorators import login_required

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

    return render(request, 'partners/auth/register.html', {
        'form': form,
        'settings': site_settings
    })

def getLogin(request):
    return render(request, 'partners/auth/login.html')

@login_required
def logoutUser(request):
    logout(request)
    messages.success(request, "You have been logged out successfully.")
    return redirect('auth:getLogin')