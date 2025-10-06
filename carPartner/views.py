import io
import uuid
import base64
from PIL import Image
from partner.models import *
from payment.models import *
from carPartner.forms import *
from django.contrib import messages
from django.core.paginator import Paginator
from django.core.files.base import ContentFile
from partner.decorators import car_owner_required
from django.shortcuts import render, redirect, get_object_or_404

@car_owner_required
def dashboard(request):
    """
    Car owner dashboard: show stats, recent bookings, revenue, reviews and booking trends.
    """
    partner = request.user

    # Summary stats
    cars = Car.objects.filter(partner=partner)
    bookings = CarBooking.objects.filter(car__partner=partner)
    payments = CarPayment.objects.filter(booking__car__partner=partner, status='success')
    reviews = CarReview.objects.filter(car__partner=partner)

    total_cars = cars.count()
    total_bookings = bookings.count()
    total_reviews = reviews.count()
    total_revenue = payments.aggregate(total=models.Sum('booking__total_price'))['total'] or 0

    recent_bookings = bookings.select_related('car', 'user').order_by('-created_at')[:5]
    recent_reviews = reviews.select_related('car', 'user').order_by('-created_at')[:5]

    from django.db.models.functions import TruncMonth
    monthly_stats = (
        bookings.annotate(month=TruncMonth('created_at'))
                .values('month')
                .annotate(count=models.Count('id'))
                .order_by('month')
    )

    context = {
        'total_cars': total_cars,
        'total_bookings': total_bookings,
        'total_reviews': total_reviews,
        'total_revenue': total_revenue,
        'recent_bookings': recent_bookings,
        'recent_reviews': recent_reviews,
        'monthly_stats': monthly_stats,
    }

    return render(request, 'partners/pages/car/dashboard.html', context)

@car_owner_required
def getCars(request):
    """
    List all cars belonging to the logged-in Car Owner partner,
    with pagination and prefetched first image.
    """
    qs = (
        Car.objects
        .filter(partner=request.user)
        .prefetch_related('images')
        .order_by('-created_at')
    )

    paginator = Paginator(qs, 10)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    context = {
        'page_obj': page_obj,
    }

    return render(request, 'partners/pages/car/cars/index.html', context)

@car_owner_required
def addCar(request):
    """
    Create a new Car, auto-assigning the logged-in Partner and save features/amenities.
    """
    if request.method == 'POST':
        form = CarForm(request.POST, request.FILES)
        # ensure partner set before clean/save
        form.instance.partner = request.user

        if form.is_valid():
            try:
                with transaction.atomic():
                    car = form.save(commit=False)
                    car.partner = request.user
                    car.save()

                    # Save amenities/features selected
                    selected_features = form.cleaned_data.get('features') or []
                    if selected_features:
                        CarFeature.objects.bulk_create([
                            CarFeature(car=car, feature=f) for f in selected_features
                        ], ignore_conflicts=True)

                    # Handle base64 images added by Dropzone
                    for name, value in request.POST.items():
                        if name.startswith('images-') and name.endswith('-base64'):
                            try:
                                if ';base64,' not in value:
                                    continue
                                fmt, imgstr = value.split(';base64,')
                                ext = fmt.split('/')[-1].strip().lower()
                                if ext not in ['jpg', 'jpeg', 'png', 'gif', 'webp']:
                                    messages.warning(request, f"Unsupported image type: {ext}")
                                    continue

                                decoded = base64.b64decode(imgstr)
                                img_io = io.BytesIO(decoded)
                                img_io.seek(0)
                                Image.open(img_io).verify()

                                img_data = ContentFile(decoded, name=f'car_image_{uuid.uuid4()}.{ext}')
                                CarImage.objects.create(car=car, image=img_data)

                            except Exception as e:
                                messages.warning(request, f"Skipped an invalid image: {e}")

                    messages.success(request, "Car created successfully with features and images.")
                    return redirect('carPartner:getCars')

            except Exception as e:
                # Catch anything unexpected to show a detailed message
                messages.error(request, f"Could not create car: {e}")
        else:
            # Show detailed field-wise errors in one toast and inline (template will render inline)
            for field, errs in form.errors.items():
                messages.error(request, f"{field}: {', '.join(errs)}")
    else:
        form = CarForm()

    context = {
        'form': form,
    }

    return render(request, 'partners/pages/car/cars/create.html', context)

@car_owner_required
def showCar(request, car_id):
    """
    Show full details about a single car:
    - Basic info
    - Images
    - Features
    - Reviews
    - Booking stats
    """
    car = get_object_or_404(
        Car.objects
           .select_related('car_brand', 'car_type')
           .prefetch_related('images', 'carfeature_set__feature', 'reviews__user'),
        pk=car_id,
        partner=request.user
    )

    features = [cf.feature for cf in car.carfeature_set.all()]
    bookings = car.bookings.select_related('user').order_by('-created_at')
    total_bookings = bookings.count()
    total_reviews = car.reviews.count()
    avg_rating = car.reviews.aggregate(avg=models.Avg('rating'))['avg'] or 0

    context = {
        'car': car,
        'images': car.images.all(),
        'features': features,
        'reviews': car.reviews.all(),
        'bookings': bookings[:5],  # recent bookings
        'total_bookings': total_bookings,
        'total_reviews': total_reviews,
        'avg_rating': round(avg_rating, 1),
    }

    return render(request, 'partners/pages/car/cars/show.html', context)

@car_owner_required
def editCar(request, car_id):
    """
    Edit an existing car; update features and images, delete removed images.
    """
    car = get_object_or_404(Car, pk=car_id, partner=request.user)

    if request.method == 'POST':
        form = CarForm(request.POST, request.FILES, instance=car)

        if form.is_valid():
            try:
                with transaction.atomic():
                    car = form.save()

                    # Replace amenities/features
                    CarFeature.objects.filter(car=car).delete()
                    selected_features = form.cleaned_data.get('features') or []
                    if selected_features:
                        CarFeature.objects.bulk_create([
                            CarFeature(car=car, feature=f) for f in selected_features
                        ], ignore_conflicts=True)

                    # Delete any existing images flagged by UI (hidden input named deleted_images[])
                    to_delete = request.POST.getlist('deleted_images[]')
                    if to_delete:
                        CarImage.objects.filter(id__in=to_delete, car=car).delete()

                    # Add any newly uploaded base64 images
                    for name, value in request.POST.items():
                        if name.startswith('images-') and name.endswith('-base64'):
                            try:
                                if ';base64,' not in value:
                                    continue
                                fmt, imgstr = value.split(';base64,')
                                ext = fmt.split('/')[-1].strip().lower()
                                if ext not in ['jpg', 'jpeg', 'png', 'gif', 'webp']:
                                    messages.warning(request, f"Unsupported image type: {ext}")
                                    continue

                                decoded = base64.b64decode(imgstr)
                                img_io = io.BytesIO(decoded)
                                img_io.seek(0)
                                Image.open(img_io).verify()

                                img_data = ContentFile(decoded, name=f'car_image_{uuid.uuid4()}.{ext}')
                                CarImage.objects.create(car=car, image=img_data)

                            except Exception as e:
                                messages.warning(request, f"Skipped an invalid image: {e}")

                    messages.success(request, "Car updated successfully.")
                    return redirect('carPartner:getCars')

            except Exception as e:
                messages.error(request, f"Could not update car: {e}")
        else:
            for field, errs in form.errors.items():
                messages.error(request, f"{field}: {', '.join(errs)}")

    else:
        form = CarForm(instance=car)

    # We no longer pass feature/image formsets; form.features initial handles amenities
    context = {
        'car': car,
        'form': form,
        'existing_images': car.images.all(),
    }

    return render(request, 'partners/pages/car/cars/edit.html', context)

@car_owner_required
def deleteCar(request, car_id):
    """
    Delete a Car belonging to the logged-in partner.
    """
    # Ensure the car exists and belongs to this partner
    car = get_object_or_404(Car, pk=car_id, partner=request.user)

    car_name = car.name
    car.delete()
    messages.success(request, f'Car "{car_name}" was deleted successfully.')

    return redirect('carPartner:getCars')


@car_owner_required
def getBookings(request):
    """
    List all bookings for cars owned by the logged-in partner.
    Supports optional status filtering and pagination.
    """
    partner = request.user

    # Base queryset: bookings for partner’s cars
    qs = CarBooking.objects.filter(car__partner=partner) \
                           .select_related('car', 'user') \
                           .order_by('-created_at')

    # Optional status filter
    status = request.GET.get('status', '')
    if status:
        qs = qs.filter(status=status)

    # Pagination (10 bookings per page)
    paginator = Paginator(qs, 10)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    context = {
        'page_obj': page_obj,
        'status_choices': CarBooking.STATUS_CHOICES,
        'current_status': status,
    }

    return render(request, 'partners/pages/car/bookings/index.html', context)

@car_owner_required
def bookingDetail(request, booking_id):
    """
    Show full details of a single booking.
    """
    booking = get_object_or_404(
        CarBooking.objects.select_related('car', 'user'),
        pk=booking_id,
        car__partner=request.user
    )

    context = {
        'booking': booking,
    }

    return render(request, 'partners/pages/car/bookings/show.html', context)

@car_owner_required
def bookingApprove(request, booking_id):
    """
    Allow partner to change booking status.
    GET: show form; POST: update status and redirect back.
    """
    booking = get_object_or_404(
        CarBooking,
        pk=booking_id,
        car__partner=request.user
    )

    if request.method == 'POST':
        new_status = request.POST.get('status')
        if new_status in dict(CarBooking.STATUS_CHOICES):
            booking.status = new_status
            booking.save(update_fields=['status'])
            messages.success(request, "Booking status updated successfully.")
            return redirect('carPartner:getBookings')
        else:
            messages.error(request, "Invalid status selected.")

    context = {
        'booking': booking,
        'status_choices': CarBooking.STATUS_CHOICES,
    }

    return render(request, 'partners/pages/car/bookings/approve.html', context)

@car_owner_required
def getPayments(request):
    """
    List all payments for car bookings of the logged-in partner.
    """
    # Fetch payments whose booking.car.partner == request.user
    payments_qs = (
        CarPayment.objects
        .select_related('booking__car', 'booking__user')
        .filter(booking__car__partner=request.user)
        .order_by('-created_at')
    )

    paginator = Paginator(payments_qs, 10)  # 10 payments per page
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    context = {
        'page_obj': page_obj,
    }

    return render(request, 'partners/pages/car/payments/index.html', context)