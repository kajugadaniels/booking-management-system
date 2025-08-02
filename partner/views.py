from partner.models import *
from django.contrib import messages
from django.contrib.auth import logout
from django.shortcuts import render, redirect
from django.contrib.auth.decorators import login_required

def getRegister(request):
    return render(request, 'partners/auth/register.html')

def getLogin(request):
    return render(request, 'partners/auth/login.html')

@login_required
def logoutUser(request):
    logout(request)
    messages.success(request, "You have been logged out successfully.")
    return redirect('auth:getLogin')