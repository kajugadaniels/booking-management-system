from payment.views import *
from django.conf import settings
from django.urls import path, re_path
from django.conf.urls.static import static

app_name = 'payment'

urlpatterns = [
    path('room/<str:invoice_number>/pay/', payRoomBooking, name='payRoomBooking'),
    path('car/<str:invoice_number>/pay/', payCarBooking, name='payCarBooking'),

    # KPay callbacks & helpers
    path('kpay/webhook/', kpay_webhook, name='kpay_webhook'),
    path('kpay/result/', kpay_result, name='kpay_result'),
    path('kpay/status/<str:refid>/', kpay_status_api, name='kpay_status_api'),
] + static(settings.STATIC_URL, document_root=settings.STATIC_ROOT) + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
