from partner.models import *
from django.contrib import messages
from django.contrib.auth import logout
from django.shortcuts import render, redirect
from partner.decorators import hotel_required
from django.contrib.auth.decorators import login_required

@hotel_required
def dashboard(request):
    return render(request, 'partners/pages/hotel/dashboard.html')