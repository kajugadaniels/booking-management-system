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

@hotel_partner_required
def getRooms(request):
    return render(request, 'partners/pages/hotel/rooms/index.html')

@hotel_partner_required
def addRoom(request):
    return render(request, 'partners/pages/hotel/rooms/create.html')

@hotel_partner_required
def showRoom(request):
    return render(request, 'partners/pages/hotel/rooms/show.html')

@hotel_partner_required
def editRoom(request):
    return render(request, 'partners/pages/hotel/rooms/edit.html')

@hotel_partner_required
def deleteRoom(request):
    pass

@hotel_partner_required
def getBookings(request):
    return render(request, 'partners/pages/hotel/bookings/index.html')

@hotel_partner_required
def bookingDetail(request):
    return render(request, 'partners/pages/hotel/bookings/show.html')

@hotel_partner_required
def bookingApprove(request):
    return render(request, 'partners/pages/hotel/bookings/approve.html')

@hotel_partner_required
def getPayments(request):
    return render(request, 'partners/pages/hotel/payments/index.html')