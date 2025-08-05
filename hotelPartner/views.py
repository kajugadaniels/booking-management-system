from hotel.models import *
from partner.models import *
from hotelPartner.forms import *
from django.contrib import messages
from django.contrib.auth import logout
from django.core.paginator import Paginator
from django.shortcuts import render, redirect
from partner.decorators import hotel_partner_required

@hotel_partner_required
def dashboard(request):
    return render(request, 'partners/pages/hotel/dashboard.html')

@hotel_partner_required
def getHotels(request):
    """
    Display a paginated list of hotels owned by the currently logged-in partner.
    """
    hotels_qs = Hotel.objects.filter(partner=request.user).order_by('-created_at')
    paginator = Paginator(hotels_qs, 10)  # Show 10 hotels per page
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    context = {
        'page_obj': page_obj,
        'total_hotels': hotels_qs.count(),
    }

    return render(request, 'partners/pages/hotel/hotels/index.html', context)

@hotel_partner_required
def addHotel(request):
    """
    Allow logged-in hotel partners to add a new hotel
    with optional image uploads using formsets.
    """
    if request.method == 'POST':
        form = HotelForm(request.POST)
        form.instance.partner = request.user

        formset = HotelImageFormSet(request.POST, request.FILES, instance=form.instance, prefix='images')

        if form.is_valid() and formset.is_valid():
            hotel = form.save()
            formset.instance = hotel
            formset.save()

            messages.success(request, "Hotel added successfully.")
            return redirect('hotelPartner:getHotels')
        else:
            messages.error(request, "Please correct the errors below.")
    else:
        form = HotelForm()
        formset = HotelImageFormSet(prefix='images')

    context = {
        'form': form,
        'image_formset': formset,
    }

    return render(request, 'partners/pages/hotel/hotels/create.html', context)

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