import io
import uuid
import base64
from PIL import Image
from partner.models import *
from payment.models import *
from carPartner.forms import *
from django.contrib import messages
from django.db import transaction, models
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
    Create a new Car, auto-assigning the logged-in Partner.
    - Saves basic Car data via ModelForm
    - Saves amenities/features from POST['features'] list (checkboxes)
    - Saves images from <input type="file" multiple> (and still supports previous base64 fallback)
    - Renders a detailed error summary if anything fails
    """
    # For feature checkbox rendering in template
    all_features = Feature.objects.all().order_by('name')

    if request.method == 'POST':
        form = CarForm(request.POST, request.FILES)
        form.instance.partner = request.user  # Needed for clean()

        # Collect selected feature IDs from simple checkboxes named "features"
        selected_feature_ids = []
        try:
            raw_ids = request.POST.getlist('features')
            selected_feature_ids = list({int(x) for x in raw_ids if str(x).isdigit()})
        except Exception:
            selected_feature_ids = []

        # Collect images from <input name="images" multiple>
        upload_files = request.FILES.getlist('images')

        # Also support your prior base64 hidden inputs (optional / fallback)
        base64_payloads = []
        for name, value in request.POST.items():
            if name.startswith('images-') and name.endswith('-base64') and ';base64,' in value:
                base64_payloads.append(value)

        form_errors = {}

        if not form.is_valid():
            # Build readable error summary
            for field_name, errs in form.errors.items():
                # Find a nice label
                try:
                    label = form.fields[field_name].label or field_name
                except Exception:
                    label = field_name
                form_errors[label] = [str(e) for e in errs]
            context = {
                'form': form,
                'all_features': all_features,
                'selected_feature_ids': set(selected_feature_ids),
                'form_errors': form_errors,
            }
            messages.error(request, "Please fix the errors below and resubmit.")
            return render(request, 'partners/pages/car/cars/create.html', context)

        # If we reach here, basic form is valid. Save atomically.
        image_errors = []
        with transaction.atomic():
            car = form.save()

            # Save amenities/features
            CarFeature.objects.filter(car=car).delete()
            if selected_feature_ids:
                # Make sure every id is valid to avoid IntegrityErrors
                valid_ids = set(Feature.objects.filter(id__in=selected_feature_ids)
                                              .values_list('id', flat=True))
                CarFeature.objects.bulk_create([
                    CarFeature(car=car, feature_id=fid) for fid in valid_ids
                ])

            # Save file uploads
            for f in upload_files:
                try:
                    CarImage.objects.create(car=car, image=f)
                except Exception as e:
                    image_errors.append(f"{getattr(f, 'name', 'image')}: {e}")

            # Save base64 uploads (fallback)
            for payload in base64_payloads:
                try:
                    fmt, imgstr = payload.split(';base64,')
                    ext = (fmt.split('/')[-1] or 'jpg').lower()
                    if ext not in ['jpg', 'jpeg', 'png', 'gif', 'webp']:
                        raise ValueError("Unsupported image type")

                    decoded = base64.b64decode(imgstr)
                    # Validate it is an image
                    img_io = io.BytesIO(decoded)
                    img_io.seek(0)
                    Image.open(img_io).verify()

                    img_data = ContentFile(decoded, name=f'car_image_{uuid.uuid4()}.{ext}')
                    CarImage.objects.create(car=car, image=img_data)
                except Exception as e:
                    image_errors.append(str(e))

        if image_errors:
            messages.warning(request, "Car saved, but some images were skipped: " + "; ".join(image_errors))
        else:
            messages.success(request, "Car created successfully!")

        return redirect('carPartner:getCars')

    # GET
    form = CarForm()
    context = {
        'form': form,
        'all_features': all_features,
        'selected_feature_ids': set(),
        'form_errors': {},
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
    Edit an existing car including:
      - Basic fields via CarForm
      - Amenities from POST['features'] checkboxes
      - Images from <input type="file" multiple> (plus base64 fallback)
      - Deleting existing images via hidden 'deleted_images' (comma-separated IDs)
      - Detailed error summary like create view
    """
    car = get_object_or_404(Car, pk=car_id, partner=request.user)

    # for amenities checklist
    all_features = Feature.objects.all().order_by('name')
    selected_feature_ids = set(car.carfeature_set.values_list('feature_id', flat=True))

    if request.method == 'POST':
        form = CarForm(request.POST, request.FILES, instance=car)

        # parse selected amenities
        try:
            raw_ids = request.POST.getlist('features')
            new_selected_ids = list({int(x) for x in raw_ids if str(x).isdigit()})
        except Exception:
            new_selected_ids = []

        # parse files + base64 payloads
        upload_files = request.FILES.getlist('images')
        base64_payloads = []
        for name, value in request.POST.items():
            if name.startswith('images-') and name.endswith('-base64') and ';base64,' in value:
                base64_payloads.append(value)

        # parse deletions (comma-separated string of ids)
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
                label = None
                try:
                    label = form.fields[field_name].label or field_name
                except Exception:
                    label = field_name
                form_errors[label] = [str(e) for e in errs]

            context = {
                'car': car,
                'form': form,
                'all_features': all_features,
                'selected_feature_ids': set(new_selected_ids) or selected_feature_ids,
                'existing_images': car.images.all(),
                'form_errors': form_errors,
            }
            messages.error(request, "Please fix the errors below and resubmit.")
            return render(request, 'partners/pages/car/cars/edit.html', context)

        # valid: save atomically
        image_errors = []
        with transaction.atomic():
            car = form.save()

            # update amenities
            valid_ids = set(Feature.objects.filter(id__in=new_selected_ids).values_list('id', flat=True))
            # replace set
            CarFeature.objects.filter(car=car).delete()
            if valid_ids:
                CarFeature.objects.bulk_create([
                    CarFeature(car=car, feature_id=fid) for fid in valid_ids
                ])
            selected_feature_ids = valid_ids  # for re-render in case of warnings

            # delete existing images explicitly requested
            if to_delete_ids:
                CarImage.objects.filter(car=car, id__in=to_delete_ids).delete()

            # add newly uploaded files
            for f in upload_files:
                try:
                    CarImage.objects.create(car=car, image=f)
                except Exception as e:
                    image_errors.append(f"{getattr(f, 'name', 'image')}: {e}")

            # add base64 images (fallback)
            for payload in base64_payloads:
                try:
                    fmt, imgstr = payload.split(';base64,')
                    ext = (fmt.split('/')[-1] or 'jpg').lower()
                    if ext not in ['jpg', 'jpeg', 'png', 'gif', 'webp']:
                        raise ValueError("Unsupported image type")

                    decoded = base64.b64decode(imgstr)
                    img_io = io.BytesIO(decoded)
                    img_io.seek(0)
                    Image.open(img_io).verify()

                    img_data = ContentFile(decoded, name=f'car_image_{uuid.uuid4()}.{ext}')
                    CarImage.objects.create(car=car, image=img_data)
                except Exception as e:
                    image_errors.append(str(e))

        if image_errors:
            messages.warning(request, "Car updated, but some images were skipped: " + "; ".join(image_errors))
        else:
            messages.success(request, "Car updated successfully!")

        return redirect('carPartner:getCars')

    # GET
    form = CarForm(instance=car)
    context = {
        'car': car,
        'form': form,
        'all_features': all_features,
        'selected_feature_ids': selected_feature_ids,
        'existing_images': car.images.all(),
        'form_errors': {},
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