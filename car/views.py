import uuid
from decimal import Decimal
from urllib.parse import urlencode as _urlencode

from django.conf import settings
from django.urls import reverse
from django.db.models import Avg
from django.contrib import messages
from django.db import IntegrityError
from django.core.mail import send_mail
from django.core.paginator import Paginator
from django.contrib.auth import get_user_model
from django.template.loader import render_to_string
from django.shortcuts import render, get_object_or_404, redirect

from car.forms import *
from car.models import *
from base.models import *
from payment.models import *
from payment.utils import validate_and_normalize_momo, normalize_msisdn, looks_like_rw_momo

UserModel = get_user_model()


def getCars(request):
    site_settings = Setting.objects.first()
    cars = Car.objects.filter(is_available=True)

    # === Filters ===
    brand = request.GET.get('car_brand')
    car_type = request.GET.get('car_type')
    condition = request.GET.get('condition')
    fuel_type = request.GET.get('fuel_type')
    transmission = request.GET.get('transmission')
    color = request.GET.get('color')
    min_year = request.GET.get('min_year')
    max_year = request.GET.get('max_year')
    min_price = request.GET.get('min_price')
    max_price = request.GET.get('max_price')
    features = request.GET.getlist('features')

    # Apply filters
    if brand:
        cars = cars.filter(car_brand_id=brand)
    if car_type:
        cars = cars.filter(car_type_id=car_type)
    if condition:
        cars = cars.filter(condition=condition)
    if fuel_type:
        cars = cars.filter(fuel_type=fuel_type)
    if transmission:
        cars = cars.filter(transmission=transmission)
    if color:
        cars = cars.filter(color=color)
    if min_year:
        cars = cars.filter(year__gte=min_year)
    if max_year:
        cars = cars.filter(year__lte=max_year)
    if min_price:
        cars = cars.filter(price_per_day__gte=min_price)
    if max_price:
        cars = cars.filter(price_per_day__lte=max_price)
    if features:
        cars = cars.filter(carfeature__feature_id__in=features).distinct()

    # === Sorting ===
    sort = request.GET.get('sort')
    if sort == 'price_asc':
        cars = cars.order_by('price_per_day')
    elif sort == 'price_desc':
        cars = cars.order_by('-price_per_day')
    else:
        cars = cars.order_by('-created_at')

    # === Pagination ===
    paginator = Paginator(cars, 9)
    page_number = request.GET.get('page')
    cars_page = paginator.get_page(page_number)

    context = {
        'settings': site_settings,
        'cars': cars_page,
        'sort': sort,
        # filter form data
        'car_brands': CarBrand.objects.all(),
        'car_types': CarType.objects.all(),
        'car_color_choices': dict(Car.COLOR_CHOICES),
        'car_features': Feature.objects.all(),
        'selected_features': list(map(int, features)) if features else [],
    }
    return render(request, 'pages/cars/index.html', context)


def _is_customer_user(user):
    return user.is_authenticated and isinstance(user, UserModel)


def carDetails(request, id):
    """
    Car details + booking + review.

    Key changes:
    - Store CarBooking.total_price **in RWF**, using the browser's hidden `pay_amount_rwf`
      (from moneyCalculator.js). If that is missing, convert USD→RWF server-side.
    - Forward `pay_amount_rwf` to payment step so KPay charges that exact amount.
    """
    site_settings = Setting.objects.first()
    car = get_object_or_404(Car, id=id)

    images = car.images.all()
    features = Feature.objects.filter(carfeature__car=car)
    reviews = car.reviews.select_related('user').all()
    average_rating = reviews.aggregate(avg=Avg('rating'))['avg'] or 0
    car_brand = car.car_brand
    similar_cars = Car.objects.filter(car_brand=car_brand, is_available=True).exclude(id=car.id)[:7]

    is_customer = request.user.is_authenticated and isinstance(request.user, UserModel)
    review_form = CarReviewForm() if is_customer else None
    booking_form = CarBookingForm() if is_customer else None

    if request.method == 'POST':
        if not is_customer:
            messages.error(request, "Please sign in with your customer account to continue.")
            login_url = f"{reverse('auth:getLogin')}?next={request.path}"
            return redirect(login_url)

        # ---- Reviews ----
        if 'submit_review' in request.POST and review_form:
            review_form = CarReviewForm(request.POST)
            if review_form.is_valid():
                if CarReview.objects.filter(user=request.user, car=car).exists():
                    messages.warning(request, "You have already submitted a review for this car.")
                else:
                    try:
                        review = review_form.save(commit=False)
                        review.user = request.user
                        review.car = car
                        review.save()

                        subject = 'Thank You for Your Review!'
                        message = render_to_string('emails/car_review_thanks.html', {
                            'user': request.user, 'car': car, 'settings': site_settings
                        })
                        send_mail(subject, '', settings.EMAIL_HOST_USER, [request.user.email], html_message=message)

                        messages.success(request, 'Your review has been submitted. Thank you!')
                        return redirect('car:carDetails', id=car.id)
                    except IntegrityError:
                        messages.error(request, "You have already submitted a review for this car.")

        # ---- Booking ----
        if 'book_car' in request.POST and booking_form:
            booking_form = CarBookingForm(request.POST)
            if booking_form.is_valid():
                booking = booking_form.save(commit=False)
                booking.user = request.user
                booking.car = car
                booking.status = 'pending'

                days = (booking.dropoff_date - booking.pickup_date).days
                if days <= 0:
                    messages.error(request, "Dropoff date must be after pickup date.")
                else:
                    # --- RWF total from client (preferred)
                    raw_client_rwf = (request.POST.get("pay_amount_rwf") or "").strip()
                    client_rwf = int("".join(ch for ch in raw_client_rwf if ch.isdigit()) or "0")

                    # --- Fallback server-side conversion if needed
                    if client_rwf <= 0:
                        usd_total = float(days) * float(car.price_per_day)
                        rate = float(getattr(settings, "USD_RWF_RATE", 1450))
                        client_rwf = int(round(usd_total * rate))

                    # Persist **RWF** in booking.total_price
                    booking.total_price = Decimal(client_rwf)
                    booking.save()

                    # Create internal payment reference
                    refid = str(uuid.uuid4()).replace("-", "")
                    CarPayment.objects.create(booking=booking, refid=refid, status='pending')
                    request.session['recent_refid'] = refid

                    # Read payment method & optional msisdn set by the booking widget
                    pmethod_choice = (request.POST.get("pmethod_choice") or "cc").lower()
                    msisdn_post = (request.POST.get("momo_msisdn") or "").strip()

                    query = {"method": pmethod_choice}

                    if pmethod_choice == "momo":
                        ok, normalized, err = validate_and_normalize_momo(msisdn_post)
                        if not ok:
                            messages.error(request, err or "Please provide a valid Rwanda Mobile Money number (078/079/072/073).")
                            context = {
                                'settings': site_settings,
                                'car': car,
                                'images': images,
                                'features': features,
                                'reviews': reviews,
                                'average_rating': round(average_rating, 1),
                                'similar_cars': similar_cars,
                                'review_form': review_form,
                                'booking_form': booking_form,
                            }
                            return render(request, 'pages/cars/show.html', context)
                        query["msisdn"] = normalized
                        try:
                            if getattr(request.user, "phone_number", "") != normalized:
                                request.user.phone_number = normalized
                                request.user.save(update_fields=["phone_number"])
                        except Exception:
                            pass

                    # Forward the **exact** amount that was persisted
                    query["pay_amount_rwf"] = str(client_rwf)

                    # Emails
                    user_subject = "Your Car Booking Has Been Received"
                    user_message = render_to_string('emails/user_car_booking_confirmation.html', {
                        'user': request.user, 'booking': booking, 'car': car, 'settings': site_settings
                    })
                    send_mail(user_subject, '', settings.EMAIL_HOST_USER, [request.user.email], html_message=user_message)

                    admin_subject = "New Car Booking Received"
                    admin_message = render_to_string('emails/admin_car_booking_notification.html', {
                        'booking': booking, 'user': request.user, 'car': car, 'settings': site_settings
                    })
                    send_mail(admin_subject, '', settings.EMAIL_HOST_USER, [settings.EMAIL_HOST_USER], html_message=admin_message)

                    messages.success(request, f"Booking created for {days} day(s). Proceed to payment.")

                    pay_url = reverse('payment:payCarBooking', kwargs={'refid': refid})
                    return redirect(f"{pay_url}?{_urlencode(query)}")

    context = {
        'settings': site_settings,
        'car': car,
        'images': images,
        'features': features,
        'reviews': reviews,
        'average_rating': round(average_rating, 1),
        'similar_cars': similar_cars,
        'review_form': review_form,
        'booking_form': booking_form,
        'is_customer': is_customer,
    }
    return render(request, 'pages/cars/show.html', context)
