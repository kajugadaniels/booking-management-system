from payment.views import *
from django.conf import settings
from django.urls import path, re_path
from django.conf.urls.static import static

app_name = 'payment'

urlpatterns = [
    # Booking entry points (what car.views / hotel.views redirect to)
    path("car/<str:refid>/pay/", pay_car_booking, name="payCarBooking"),
    path("room/<str:refid>/pay/", pay_room_booking, name="payRoomBooking"),

    # KPay callbacks + status
    path("kpay/webhook/", kpay_webhook, name="kpay_webhook"),
    path("kpay/status/<str:refid>/", kpay_status, name="kpay_status"),
    path("kpay/redirect/", kpay_redirect, name="kpay_redirect"),

    # Simple final landing pages after payment
    path("success/", payment_success, name="payment_success"),
    path("failed/", payment_failed, name="payment_failed"),
] + static(settings.STATIC_URL, document_root=settings.STATIC_ROOT) + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
