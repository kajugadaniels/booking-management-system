from partner.models import *
from django.contrib import messages
from django.contrib.auth import logout
from django.shortcuts import render, redirect
from partner.decorators import hotel_partner_required

@hotel_partner_required
def dashboard(request):
    return render(request, 'partners/pages/hotel/dashboard.html')

@hotel_partner_required
def getHotels(request):
    return render(request, 'partners/pages/hotel/hotels/index.html')

@hotel_partner_required
def addHotel(request):
    return render(request, 'partners/pages/hotel/hotels/create.html')

@hotel_partner_required
def showHotel(request):
    return render(request, 'partners/pages/hotel/hotels/show.html')

@hotel_partner_required
def editHotel(request):
    return render(request, 'partners/pages/hotel/hotels/edit.html')

@hotel_partner_required
def deleteHotel(request):
    pass