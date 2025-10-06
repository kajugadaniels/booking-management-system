import io
import uuid
import base64
from PIL import Image
from hotel.models import *
from partner.models import *
from payment.models import *
from hotelPartner.forms import *
from django.db import transaction
from django.contrib import messages
from django.contrib.auth import logout
from django.core.paginator import Paginator
from django.core.files.base import ContentFile
from partner.decorators import hotel_partner_required
from django.shortcuts import render, redirect, get_object_or_404

@hotel_partner_required
def dashboard(request):
    """
    Hotel partner dashboard: show stats, recent bookings, revenue, and feedback overview.
    """
    partner = request.user

    # Query hotel assets
    hotels = Hotel.objects.filter(partner=partner)
    rooms = HotelRoom.objects.filter(hotel__partner=partner)
    bookings = RoomBooking.objects.filter(room__hotel__partner=partner)
    payments = RoomPayment.objects.filter(booking__room__hotel__partner=partner, status='success')

    total_hotels = hotels.count()
    total_rooms = rooms.count()
    total_bookings = bookings.count()
    total_reviews = HotelReview.objects.filter(hotel__partner=partner).count()
    total_room_reviews = RoomReview.objects.filter(room__hotel__partner=partner).count()
    total_revenue = payments.aggregate(total=models.Sum('booking__total_price'))['total'] or 0

    recent_bookings = bookings.select_related('room', 'user').order_by('-created_at')[:5]
    recent_reviews = HotelReview.objects.filter(hotel__partner=partner).select_related('hotel', 'user').order_by('-created_at')[:5]

    # Optional: monthly booking count (for chart)
    from django.db.models.functions import TruncMonth
    monthly_stats = (
        bookings.annotate(month=TruncMonth('created_at'))
                .values('month')
                .annotate(count=models.Count('id'))
                .order_by('month')
    )

    context = {
        'total_hotels': total_hotels,
        'total_rooms': total_rooms,
        'total_bookings': total_bookings,
        'total_reviews': total_reviews,
        'total_room_reviews': total_room_reviews,
        'total_revenue': total_revenue,
        'recent_bookings': recent_bookings,
        'recent_reviews': recent_reviews,
        'monthly_stats': monthly_stats,
    }

    return render(request, 'partners/pages/hotel/dashboard.html', context)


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
    Create a hotel:
      - Basic fields via HotelForm
      - Images via <input type="file" multiple> (plus base64 fallback)
      - Detailed error summary
    """
    if request.method == 'POST':
        form = HotelForm(request.POST)
        form.instance.partner = request.user

        # files + base64 payloads
        upload_files = request.FILES.getlist('images')
        base64_payloads = [
            v for k, v in request.POST.items()
            if k.startswith('images-') and k.endswith('-base64') and ';base64,' in v
        ]

        form_errors = {}
        if not form.is_valid():
            for field_name, errs in form.errors.items():
                try:
                    label = form.fields[field_name].label or field_name
                except Exception:
                    label = field_name
                form_errors[label] = [str(e) for e in errs]

            context = {
                'form': form,
                'form_errors': form_errors,
            }
            messages.error(request, "Please fix the errors below and resubmit.")
            return render(request, 'partners/pages/hotel/hotels/create.html', context)

        image_errors = []
        with transaction.atomic():
            hotel = form.save()

            # file uploads
            for f in upload_files:
                try:
                    HotelImage.objects.create(hotel=hotel, image=f)
                except Exception as e:
                    image_errors.append(f"{getattr(f, 'name', 'image')}: {e}")

            # base64 fallback (with optional caption)
            for name, value in request.POST.items():
                if not (name.startswith('images-') and name.endswith('-base64') and ';base64,' in value):
                    continue
                try:
                    fmt, imgstr = value.split(';base64,')
                    ext = (fmt.split('/')[-1] or 'jpg').lower()
                    if ext not in ['jpg', 'jpeg', 'png', 'gif', 'webp']:
                        raise ValueError("Unsupported image type")

                    decoded = base64.b64decode(imgstr)
                    img_io = io.BytesIO(decoded)
                    img_io.seek(0)
                    Image.open(img_io).verify()

                    img_data = ContentFile(decoded, name=f'hotel_image_{uuid.uuid4()}.{ext}')
                    caption = request.POST.get(name.replace('-base64', '-caption'), '')
                    HotelImage.objects.create(hotel=hotel, image=img_data, caption=caption)
                except Exception as e:
                    image_errors.append(str(e))

        if image_errors:
            messages.warning(request, "Hotel saved, but some images were skipped: " + "; ".join(image_errors))
        else:
            messages.success(request, "Hotel added successfully.")
        return redirect('hotelPartner:getHotels')

    # GET
    form = HotelForm()
    return render(
        request,
        'partners/pages/hotel/hotels/create.html',
        {'form': form, 'form_errors': {}}
    )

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
    Edit a hotel:
      - Basic fields via HotelForm
      - Add new images (file input + base64 fallback)
      - Delete existing images by IDs (hidden input 'deleted_images')
      - Detailed error summary
    """
    hotel = get_object_or_404(Hotel, pk=hotel_id, partner=request.user)

    if request.method == 'POST':
        form = HotelForm(request.POST, instance=hotel)

        upload_files = request.FILES.getlist('images')
        base64_payloads = [
            v for k, v in request.POST.items()
            if k.startswith('images-') and k.endswith('-base64') and ';base64,' in v
        ]

        # parse deletions (comma-separated ids)
        deleted_raw = (request.POST.get('deleted_images', '') or '').strip(',')
        to_delete_ids = []
        if deleted_raw:
            try:
                to_delete_ids = [int(x) for x in deleted_raw.split(',') if x.strip().isdigit()]
            except Exception:
                to_delete_ids = []

        form_errors = {}
        if not form.is_valid():
            for field_name, errs in form.errors.items():
                try:
                    label = form.fields[field_name].label or field_name
                except Exception:
                    label = field_name
                form_errors[label] = [str(e) for e in errs]

            context = {
                'hotel': hotel,
                'form': form,
                'existing_images': hotel.images.all(),
                'form_errors': form_errors,
            }
            messages.error(request, "Please fix the errors below and resubmit.")
            return render(request, 'partners/pages/hotel/hotels/edit.html', context)

        image_errors = []
        with transaction.atomic():
            form.save()

            # deletions
            if to_delete_ids:
                HotelImage.objects.filter(hotel=hotel, id__in=to_delete_ids).delete()

            # new file uploads
            for f in upload_files:
                try:
                    HotelImage.objects.create(hotel=hotel, image=f)
                except Exception as e:
                    image_errors.append(f"{getattr(f, 'name', 'image')}: {e}")

            # base64 fallback
            for name, value in request.POST.items():
                if not (name.startswith('images-') and name.endswith('-base64') and ';base64,' in value):
                    continue
                try:
                    fmt, imgstr = value.split(';base64,')
                    ext = (fmt.split('/')[-1] or 'jpg').lower()
                    if ext not in ['jpg', 'jpeg', 'png', 'gif', 'webp']:
                        raise ValueError("Unsupported image type")

                    decoded = base64.b64decode(imgstr)
                    img_io = io.BytesIO(decoded)
                    img_io.seek(0)
                    Image.open(img_io).verify()

                    img_data = ContentFile(decoded, name=f'hotel_image_{uuid.uuid4()}.{ext}')
                    caption = request.POST.get(name.replace('-base64', '-caption'), '')
                    HotelImage.objects.create(hotel=hotel, image=img_data, caption=caption)
                except Exception as e:
                    image_errors.append(str(e))

        if image_errors:
            messages.warning(request, "Hotel updated, but some images were skipped: " + "; ".join(image_errors))
        else:
            messages.success(request, "Hotel updated successfully.")
        return redirect('hotelPartner:showHotel', hotel_id=hotel.id)

    # GET
    form = HotelForm(instance=hotel)
    return render(
        request,
        'partners/pages/hotel/hotels/edit.html',
        {
            'form': form,
            'hotel': hotel,
            'existing_images': hotel.images.all(),
            'form_errors': {},
        }
    )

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
    Create a new room for one of the partner's hotels:
      - Basic fields via HotelRoomForm (hotel assigned from a visible <select>)
      - Amenities via POST list "amenities"
      - Images via <input type="file" multiple> (plus base64 fallback)
      - Detailed error summary
    """
    hotels_qs = request.user.hotels.all().order_by('name')
    if not hotels_qs.exists():
        messages.error(request, "You must add at least one hotel before adding rooms.")
        return redirect('hotelPartner:getHotels')

    amenities_qs = Amenity.objects.all().order_by('name')

    if request.method == 'POST':
        form = HotelRoomForm(request.POST)
        # hotel selection from a regular <select name="hotel">
        selected_hotel_id = (request.POST.get('hotel') or '').strip()

        # parse amenities
        try:
            selected_amenity_ids = list({int(x) for x in request.POST.getlist('amenities') if str(x).isdigit()})
        except Exception:
            selected_amenity_ids = []

        # parse images
        upload_files = request.FILES.getlist('images')
        base64_payloads = [
            v for k, v in request.POST.items()
            if k.startswith('images-') and k.endswith('-base64') and ';base64,' in v
        ]

        # attach hotel to instance (validate later)
        room_hotel = None
        if selected_hotel_id:
            try:
                room_hotel = hotels_qs.get(pk=selected_hotel_id)
                form.instance.hotel = room_hotel
            except Hotel.DoesNotExist:
                # handled in error summary below
                pass

        form_errors = {}
        if not room_hotel:
            form_errors['Hotel'] = ["Please select a valid hotel you own."]

        if not form.is_valid() or form_errors:
            # collect form errors (field → messages)
            for field_name, errs in form.errors.items():
                try:
                    label = form.fields[field_name].label or field_name
                except Exception:
                    label = field_name
                form_errors.setdefault(label, [])
                form_errors[label].extend([str(e) for e in errs])

            context = {
                'form': form,
                'hotels': hotels_qs,
                'amenities': amenities_qs,
                'selected_hotel_id': selected_hotel_id,
                'selected_amenity_ids': set(selected_amenity_ids),
                'form_errors': form_errors,
            }
            messages.error(request, "Please fix the errors below and resubmit.")
            return render(request, 'partners/pages/hotel/rooms/create.html', context)

        image_errors = []
        with transaction.atomic():
            room = form.save(commit=False)
            room.hotel = room_hotel
            room.save()

            # save amenities
            valid_amenity_ids = set(Amenity.objects.filter(id__in=selected_amenity_ids).values_list('id', flat=True))
            if valid_amenity_ids:
                RoomAmenity.objects.bulk_create([
                    RoomAmenity(room=room, amenity_id=aid) for aid in valid_amenity_ids
                ])

            # save uploaded files
            for f in upload_files:
                try:
                    RoomImage.objects.create(room=room, image=f)
                except Exception as e:
                    image_errors.append(f"{getattr(f, 'name', 'image')}: {e}")

            # save base64 images (optional)
            for name, value in request.POST.items():
                if not (name.startswith('images-') and name.endswith('-base64') and ';base64,' in value):
                    continue
                try:
                    fmt, imgstr = value.split(';base64,')
                    ext = (fmt.split('/')[-1] or 'jpg').lower()
                    if ext not in ['jpg', 'jpeg', 'png', 'gif', 'webp']:
                        raise ValueError("Unsupported image type")
                    decoded = base64.b64decode(imgstr)
                    img = io.BytesIO(decoded); img.seek(0); Image.open(img).verify()
                    img_data = ContentFile(decoded, name=f'room_image_{uuid.uuid4()}.{ext}')
                    caption = request.POST.get(name.replace('-base64', '-caption'), '')
                    RoomImage.objects.create(room=room, image=img_data, caption=caption)
                except Exception as e:
                    image_errors.append(str(e))

        if image_errors:
            messages.warning(request, "Room saved, but some images were skipped: " + "; ".join(image_errors))
        else:
            messages.success(request, "Room added successfully.")
        return redirect('hotelPartner:getRooms')

    # GET
    form = HotelRoomForm()
    context = {
        'form': form,
        'hotels': hotels_qs,
        'amenities': amenities_qs,
        'selected_hotel_id': '',
        'selected_amenity_ids': set(),
        'form_errors': {},
    }

    return render(request, 'partners/pages/hotel/rooms/create.html', context)

@hotel_partner_required
def showRoom(request, room_id):
    """
    Display detailed information about a specific room,
    including hotel, images, amenities, and reviews.
    """
    room = get_object_or_404(
        HotelRoom.objects
        .select_related('hotel')
        .prefetch_related('images', 'room_amenities__amenity', 'reviews__user'),
        pk=room_id,
        hotel__partner=request.user  # Ensure partner owns the hotel
    )

    context = {
        'room': room,
        'hotel': room.hotel,
        'images': room.images.all(),
        'amenities': room.room_amenities.all(),
        'reviews': room.reviews.all(),
    }

    return render(request, 'partners/pages/hotel/rooms/show.html', context)

@hotel_partner_required
def editRoom(request, room_id):
    """
    Edit a room:
      - Basic fields via form
      - Amenities via POST list "amenities"
      - Add new images (file + base64 fallback)
      - Delete existing images via hidden 'deleted_images' (comma-sep ids)
      - Detailed error summary
    """
    room = get_object_or_404(
        HotelRoom.objects.select_related('hotel'),
        pk=room_id,
        hotel__partner=request.user
    )

    amenities_qs = Amenity.objects.all().order_by('name')
    selected_amenity_ids = set(room.room_amenities.values_list('amenity_id', flat=True))

    if request.method == 'POST':
        form = HotelRoomForm(request.POST, instance=room)

        # incoming amenities
        try:
            new_selected_ids = list({int(x) for x in request.POST.getlist('amenities') if str(x).isdigit()})
        except Exception:
            new_selected_ids = []

        # images
        upload_files = request.FILES.getlist('images')
        base64_payloads = [
            v for k, v in request.POST.items()
            if k.startswith('images-') and k.endswith('-base64') and ';base64,' in v
        ]

        # deletions
        deleted_raw = (request.POST.get('deleted_images', '') or '').strip(',')
        to_delete_ids = []
        if deleted_raw:
            try:
                to_delete_ids = [int(x) for x in deleted_raw.split(',') if x.strip().isdigit()]
            except Exception:
                to_delete_ids = []

        form_errors = {}
        if not form.is_valid():
            for field_name, errs in form.errors.items():
                try:
                    label = form.fields[field_name].label or field_name
                except Exception:
                    label = field_name
                form_errors[label] = [str(e) for e in errs]

            context = {
                'form': form,
                'room': room,
                'existing_images': room.images.all(),
                'amenities': amenities_qs,
                'selected_amenity_ids': set(new_selected_ids) or selected_amenity_ids,
                'form_errors': form_errors,
            }
            messages.error(request, "Please fix the errors below and resubmit.")
            return render(request, 'partners/pages/hotel/rooms/edit.html', context)

        image_errors = []
        with transaction.atomic():
            form.save()

            # replace amenities
            valid_ids = set(Amenity.objects.filter(id__in=new_selected_ids).values_list('id', flat=True))
            RoomAmenity.objects.filter(room=room).delete()
            if valid_ids:
                RoomAmenity.objects.bulk_create([
                    RoomAmenity(room=room, amenity_id=aid) for aid in valid_ids
                ])
            selected_amenity_ids = valid_ids

            # delete requested images
            if to_delete_ids:
                RoomImage.objects.filter(room=room, id__in=to_delete_ids).delete()

            # new file uploads
            for f in upload_files:
                try:
                    RoomImage.objects.create(room=room, image=f)
                except Exception as e:
                    image_errors.append(f"{getattr(f, 'name', 'image')}: {e}")

            # base64 fallback
            for name, value in request.POST.items():
                if not (name.startswith('images-') and name.endswith('-base64') and ';base64,' in value):
                    continue
                try:
                    fmt, imgstr = value.split(';base64,')
                    ext = (fmt.split('/')[-1] or 'jpg').lower()
                    if ext not in ['jpg', 'jpeg', 'png', 'gif', 'webp']:
                        raise ValueError("Unsupported image type")
                    decoded = base64.b64decode(imgstr)
                    img = io.BytesIO(decoded); img.seek(0); Image.open(img).verify()
                    img_data = ContentFile(decoded, name=f'room_image_{uuid.uuid4()}.{ext}')
                    RoomImage.objects.create(room=room, image=img_data)
                except Exception as e:
                    image_errors.append(str(e))

        if image_errors:
            messages.warning(request, "Room updated, but some images were skipped: " + "; ".join(image_errors))
        else:
            messages.success(request, "Room updated successfully.")
        return redirect('hotelPartner:showRoom', room_id=room.id)

    # GET
    form = HotelRoomForm(instance=room)
    context = {
        'form': form,
        'room': room,
        'existing_images': room.images.all(),
        'amenities': amenities_qs,
        'selected_amenity_ids': selected_amenity_ids,
        'form_errors': {},
    }

    return render(request, 'partners/pages/hotel/rooms/edit.html', context)

@hotel_partner_required
def deleteRoom(request, room_id):
    """
    Delete a Room belonging to a hotel owned by the logged-in partner.
    """
    room = get_object_or_404(
        HotelRoom,
        pk=room_id,
        hotel__partner=request.user  # Ensure ownership
    )

    room_name = room.name
    room.delete()

    messages.success(request, f'Room "{room_name}" was deleted successfully.')

    return redirect('hotelPartner:getRooms')

@hotel_partner_required
def getBookings(request):
    """
    Retrieve and paginate all room bookings for the partner's hotels.
    Supports optional filtering by booking status.
    """
    partner = request.user

    # Base queryset: bookings for rooms in this partner's hotels
    bookings_qs = RoomBooking.objects.filter(room__hotel__partner=partner) \
                                     .select_related('room', 'user', 'room__hotel') \
                                     .order_by('-created_at')

    # Optional status filter
    status = request.GET.get('status', '')
    if status:
        bookings_qs = bookings_qs.filter(status=status)

    paginator = Paginator(bookings_qs, 10)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    context = {
        'page_obj': page_obj,
        'status_choices': RoomBooking.STATUS_CHOICES,
        'current_status': status,
    }

    return render(request, 'partners/pages/hotel/bookings/index.html', context)

@hotel_partner_required
def bookingDetail(request, booking_id):
    """
    Show detailed information about a single room booking.
    Access restricted to the hotel partner who owns the room's hotel.
    """
    booking = get_object_or_404(
        RoomBooking.objects.select_related('room__hotel', 'user'),
        pk=booking_id,
        room__hotel__partner=request.user
    )

    context = {
        'booking': booking,
    }

    return render(request, 'partners/pages/hotel/bookings/show.html', context)

@hotel_partner_required
def bookingApprove(request, booking_id):
    """
    Allow the partner to update the status of a room booking.
    GET: show form
    POST: update status
    """
    booking = get_object_or_404(
        RoomBooking,
        pk=booking_id,
        room__hotel__partner=request.user
    )

    if request.method == 'POST':
        new_status = request.POST.get('status')
        valid_statuses = dict(RoomBooking.STATUS_CHOICES).keys()

        if new_status in valid_statuses:
            booking.status = new_status
            booking.save(update_fields=['status'])
            messages.success(request, "Booking status updated successfully.")
            return redirect('hotelPartner:bookingDetail', booking_id=booking.id)
        else:
            messages.error(request, "Invalid status selected.")

    context = {
        'booking': booking,
        'status_choices': RoomBooking.STATUS_CHOICES,
    }

    return render(request, 'partners/pages/hotel/bookings/approve.html', context)


@hotel_partner_required
def getPayments(request):
    """
    List all payments for room bookings of the logged-in hotel partner.
    """
    payments_qs = (
        RoomPayment.objects
        .select_related('booking__room__hotel', 'booking__user')
        .filter(booking__room__hotel__partner=request.user)
        .order_by('-created_at')
    )

    paginator = Paginator(payments_qs, 10)  # 10 payments per page
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    context = {
        'page_obj': page_obj,
    }

    return render(request, 'partners/pages/hotel/payments/index.html', context)