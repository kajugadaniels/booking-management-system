from partner.models import *
from carPartner.forms import *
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
    """
    Display & process the 'Add New Car' form.
    Automatically associates the new Car with request.user.
    """
    if request.method == 'POST':
        form = CarForm(request.POST)
        if form.is_valid():
            car = form.save(commit=False)
            car.partner = request.user
            car.save()
            messages.success(request, "Car created successfully.")
            return redirect('carPartner:getCars')
        else:
            messages.error(request, "Please correct the errors below.")
    else:
        form = CarForm()

    context = {
        'form': form
    }

    return render(request, 'partners/pages/car/cars/create.html', context)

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