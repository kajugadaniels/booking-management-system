from partner.models import *
from django.contrib import messages
from django.contrib.auth import logout
from django.shortcuts import render, redirect
from partner.decorators import car_owner_required
from django.contrib.auth.decorators import login_required

@car_owner_required
def dashboard(request):
    return render(request, 'partners/pages/car/dashboard.html')