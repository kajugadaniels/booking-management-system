import uuid
from car.forms import *
from car.models import *
from base.models import *
from payment.utils import *
from payment.models import *
from django.urls import reverse
from django.db.models import Avg
from django.contrib import messages
from django.db import IntegrityError
from django.core.mail import send_mail
from django.core.paginator import Paginator
from django.contrib.auth import get_user_model
from django.template.loader import render_to_string
from django.shortcuts import render, get_object_or_404, redirect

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

        # Required for filter form
        'car_brands': CarBrand.objects.all(),
        'car_types': CarType.objects.all(),
        'car_color_choices': dict(Car.COLOR_CHOICES),
        'car_features': Feature.objects.all(),
        'selected_features': list(map(int, features)) if features else [],
    }

    return render(request, 'pages/cars/index.html', context)

def _is_customer_user(user):
    # Only our AUTH_USER_MODEL (account.User) is allowed to book/review
    return user.is_authenticated and isinstance(user, UserModel)

def carDetails(request, id):
    """
    Car details + booking + review.

    - Accepts payment method selection from the booking form:
      * pmethod_choice: 'cc' or 'momo'
      * momo_msisdn: optional, validated when pmethod_choice == 'momo'
      * pay_amount_rwf: browser-computed integer (preferred by payment view)
    - On valid booking, creates a CarPayment and redirects to the payment step
      with the chosen method, optional msisdn, and pay_amount_rwf.
    """
    # Local imports keep this function self-contained even if module imports lag behind.
    from urllib.parse import urlencode
    from django.conf import settings
    from payment.utils import validate_and_normalize_momo  # (ok: bool, normalized: str, err: str)

    site_settings = Setting.objects.first()
    car = get_object_or_404(Car, id=id)

    images = car.images.all()
    features = Feature.objects.filter(carfeature__car=car)
    reviews = car.reviews.select_related('user').all()
    average_rating = reviews.aggregate(avg=Avg('rating'))['avg'] or 0
    car_brand = car.car_brand
    similar_cars = Car.objects.filter(car_brand=car_brand, is_available=True).exclude(id=car.id)[:7]

    # Only allow our customer user model to post reviews/bookings
    is_customer = request.user.is_authenticated and isinstance(request.user, UserModel)
    review_form = CarReviewForm() if is_customer else None
    booking_form = CarBookingForm() if is_customer else None

    if request.method == 'POST':
        # If not a customer user, bounce to login (with return path)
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
                            'user': request.user,
                            'car': car,
                            'settings': site_settings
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
                    booking.total_price = days * car.price_per_day
                    booking.save()

                    # Create our internal payment reference
                    refid = str(uuid.uuid4()).replace("-", "")
                    CarPayment.objects.create(booking=booking, refid=refid, status='pending')
                    request.session['recent_refid'] = refid

                    # Read method + optional msisdn from the form (set by the booking widget JS)
                    pmethod_choice = (request.POST.get("pmethod_choice") or "cc").lower()
                    msisdn_post = (request.POST.get("momo_msisdn") or "").strip()
                    pay_amount_rwf = (request.POST.get("pay_amount_rwf") or "").strip()

                    # Build query for the payment step
                    query = {"method": pmethod_choice}

                    if pmethod_choice == "momo":
                        # Server-side validation/normalization for safety
                        ok, normalized, err = validate_and_normalize_momo(msisdn_post)
                        if not ok:
                            messages.error(request, err or "Please provide a valid Rwanda Mobile Money number (078/079/072/073).")
                            # Re-render with context so the user can correct the number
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

                        query["msisdn"] = normalized

                        # Optionally persist normalized phone on profile (non-blocking)
                        try:
                            if getattr(request.user, "phone_number", "") != normalized:
                                request.user.phone_number = normalized
                                request.user.save(update_fields=["phone_number"])
                        except Exception:
                            pass  # don't break booking if saving profile fails

                    # Forward browser-computed RWF amount if present and valid
                    amt_digits = "".join(ch for ch in pay_amount_rwf if ch.isdigit())
                    if amt_digits and int(amt_digits) > 0:
                        query["pay_amount_rwf"] = amt_digits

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

                    # Redirect to payment with the chosen method (+ msisdn/pay_amount_rwf if present)
                    pay_url = reverse('payment:payCarBooking', kwargs={'refid': refid})
                    from urllib.parse import urlencode as _urlencode
                    return redirect(f"{pay_url}?{_urlencode(query)}")

    # ---- Render page ----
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
