from payment.views import *
from django.conf import settings
from django.urls import path, re_path
from django.conf.urls.static import static

app_name = 'payment'

urlpatterns = [
    path("start/<uuid:booking_uid>/", start_payment, name="kpay_start_with_booking"),
    path("start/", start_payment, name="kpay_start"),
    path("kpay/webhook/", kpay_webhook, name="kpay_webhook"),     # returl
    path("kpay/status/<str:refid>/", kpay_status, name="kpay_status"),
    path("kpay/redirect/", kpay_redirect, name="kpay_redirect"),
] + static(settings.STATIC_URL, document_root=settings.STATIC_ROOT) + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
