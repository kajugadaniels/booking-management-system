from partner.models import *
from django.contrib import messages
from django.contrib.auth import logout
from django.shortcuts import render, redirect
from partner.decorators import car_owner_required

@car_owner_required
def dashboard(request):
    return render(request, 'partners/pages/car/dashboard.html')

@car_owner_required
def getCars(request):
    return render(request, 'partners/pages/car/cars/index.html')

@car_owner_required
def addCar(request):
    return render(request, 'partners/pages/car/cars/create.html')

@car_owner_required
def editCar(request):
    return render(request, 'partners/pages/car/cars/edit.html')

@car_owner_required
def deleteCar(request):
    pass

@car_owner_required
def getBookings(request):
    return render(request, 'partners/pages/car/bookings/index.html')

@car_owner_required
def bookingApprove(request):
    return render(request, 'partners/pages/car/bookings/approve.html')

@car_owner_required
def getPayments(request):
    return render(request, 'partners/pages/car/payments/index.html')