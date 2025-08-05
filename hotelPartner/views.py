from hotel.models import *
from partner.models import *
from hotelPartner.forms import *
from django.contrib import messages
from django.contrib.auth import logout
from django.core.paginator import Paginator
from partner.decorators import hotel_partner_required
from django.shortcuts import render, redirect, get_object_or_404

@hotel_partner_required
def dashboard(request):
    return render(request, 'partners/pages/hotel/dashboard.html')

@hotel_partner_required
def getHotels(request):
    """List all hotels belonging to this partner, with search & pagination."""
    qs = Hotel.objects.filter(partner=request.partner).order_by('-created_at')
    q = request.GET.get('q','')
    if q:
        qs = qs.filter(name__icontains=q)
    paginator = Paginator(qs, 10)
    page = request.GET.get('page')
    hotels = paginator.get_page(page)

    context = {
        'hotels': hotels, 'q': q
    }

    return render(request, 'partners/pages/hotel/hotels/index.html', context)

@hotel_partner_required
def addHotel(request):
    """Create a new Hotel with images."""
    form = HotelForm(request.POST or None)
    formset = HotelImageFormSet(request.POST or None, request.FILES or None)
    if request.method=='POST' and form.is_valid() and formset.is_valid():
        hotel = form.save(commit=False)
        hotel.partner = request.partner
        hotel.save()
        formset.instance = hotel
        formset.save()
        messages.success(request, "Hotel created successfully.")
        return redirect('hotelPartner:showHotel', pk=hotel.pk)

    context = {
        'form': form,
        'formset': formset
    }

    return render(request, 'partners/pages/hotel/hotels/create.html', context)

@hotel_partner_required
def showHotel(request, pk):
    """Detail view: hotel info, images, reviews & rooms in tabs."""
    hotel = get_object_or_404(Hotel, pk=pk, partner=request.partner)
    reviews = hotel.reviews.select_related('user').order_by('-created_at')
    rooms   = hotel.rooms.prefetch_related('images').order_by('-created_at')

    context = {
        'hotel': hotel,
        'reviews': reviews,
        'rooms': rooms
    }

    return render(request, 'partners/pages/hotel/hotels/show.html', context)

@hotel_partner_required
def editHotel(request, pk):
    """Edit hotel & its images."""
    hotel = get_object_or_404(Hotel, pk=pk, partner=request.partner)
    form = HotelForm(request.POST or None, instance=hotel)
    formset = HotelImageFormSet(request.POST or None, request.FILES or None, instance=hotel)
    if request.method=='POST' and form.is_valid() and formset.is_valid():
        form.save()
        formset.save()
        messages.success(request, "Hotel updated successfully.")
        return redirect('hotelPartner:showHotel', pk=hotel.pk)

    context = {
        'form': form,
        'formset': formset,
        'hotel': hotel
    }

    return render(request, 'partners/pages/hotel/hotels/edit.html', context)

@hotel_partner_required
def deleteHotel(request, pk):
    """Delete a hotel after confirmation."""
    hotel = get_object_or_404(Hotel, pk=pk, partner=request.partner)
    hotel.delete()

    messages.success(request, "Hotel deleted.")

    return redirect('hotelPartner:getHotels')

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