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
def showHotel(request, hotel_id):
    """
    Show detailed information about a hotel owned by the current partner.
    Includes hotel info, images, reviews, and related rooms.
    """
    hotel = get_object_or_404(
        Hotel.objects.prefetch_related('images', 'reviews__user', 'rooms__images'),
        pk=hotel_id,
        partner=request.user
    )

    context = {
        'hotel': hotel,
        'images': hotel.images.all(),
        'reviews': hotel.reviews.all(),
        'rooms': hotel.rooms.all(),
    }

    return render(request, 'partners/pages/hotel/hotels/show.html', context)

@hotel_partner_required
def editHotel(request, hotel_id):
    """
    Allow hotel partners to edit hotel details and manage hotel images.
    """
    hotel = get_object_or_404(Hotel, pk=hotel_id, partner=request.user)

    if request.method == 'POST':
        form = HotelForm(request.POST, instance=hotel)
        formset = HotelImageFormSet(request.POST, request.FILES, instance=hotel, prefix='images')

        if form.is_valid() and formset.is_valid():
            form.save()
            formset.save()

            messages.success(request, "Hotel updated successfully.")
            return redirect('hotelPartner:showHotel', hotel_id=hotel.id)
        else:
            messages.error(request, "Please correct the errors below.")
    else:
        form = HotelForm(instance=hotel)
        formset = HotelImageFormSet(instance=hotel, prefix='images')

    context = {
        'form': form,
        'image_formset': formset,
        'hotel': hotel,
    }

    return render(request, 'partners/pages/hotel/hotels/edit.html', context)

@hotel_partner_required
def deleteHotel(request, hotel_id):
    """
    Delete a Hotel belonging to the logged-in partner.
    """
    # Ensure the car exists and belongs to this partner
    hotel = get_object_or_404(Hotel, pk=hotel_id, partner=request.user)

    hotel_name = hotel.name
    hotel.delete()
    messages.success(request, f'Hotel "{hotel_name}" was deleted successfully.')

    return redirect('hotelPartner:getHotels')

@hotel_partner_required
def getRooms(request):
    """
    Retrieve and paginate all hotel rooms owned by the current partner.
    """
    rooms_qs = HotelRoom.objects.filter(hotel__partner=request.user) \
                                 .select_related('hotel') \
                                 .prefetch_related('images') \
                                 .order_by('-created_at')

    paginator = Paginator(rooms_qs, 10)  # Show 10 rooms per page
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    context = {
        'page_obj': page_obj,
        'total_rooms': rooms_qs.count(),
    }

    return render(request, 'partners/pages/hotel/rooms/index.html', context)

@hotel_partner_required
def addRoom(request):
    """
    Allow hotel partners to add a new room to their hotel
    with image uploads and amenity selection.
    """
    # Fetch all hotels owned by the current partner
    hotels = Hotel.objects.filter(partner=request.user)

    if request.method == 'POST':
        form = HotelRoomForm(request.POST)
        image_fs = RoomImageFormSet(request.POST, request.FILES, prefix='images')
        amenity_fs = RoomAmenityFormSet(request.POST, prefix='amenities')

        hotel_id = request.POST.get('hotel')
        try:
            selected_hotel = hotels.get(pk=hotel_id)
        except (Hotel.DoesNotExist, ValueError, TypeError):
            selected_hotel = None

        if selected_hotel:
            form.instance.hotel = selected_hotel

        if form.is_valid() and selected_hotel and image_fs.is_valid() and amenity_fs.is_valid():
            room = form.save()
            image_fs.instance = room
            image_fs.save()
            amenity_fs.instance = room
            amenity_fs.save()

            messages.success(request, "Room created successfully!")
            return redirect('hotelPartner:getRooms')
        else:
            messages.error(request, "Please correct the errors below.")
    else:
        form = HotelRoomForm()
        image_fs = RoomImageFormSet(prefix='images')
        amenity_fs = RoomAmenityFormSet(prefix='amenities')
        selected_hotel = None

    context = {
        'form': form,
        'image_formset': image_fs,
        'amenity_formset': amenity_fs,
        'hotels': hotels,
        'selected_hotel': selected_hotel,
    }

    return render(request, 'partners/pages/hotel/rooms/create.html', context)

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