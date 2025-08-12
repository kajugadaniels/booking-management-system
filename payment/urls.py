from payment.views import *
from django.conf import settings
from django.urls import path, re_path
from django.conf.urls.static import static

app_name = 'payment'

urlpatterns = [
    # Start payment (will create the KPay charge and redirect to checkout)
    path('room/<str:refid>/pay/', payRoomBooking, name='payRoomBooking'),
    path('car/<str:refid>/pay/', payCarBooking, name='payCarBooking'),

    # KPay async postback (webhook)
    path('kpay/webhook/', kpay_webhook, name='kpay_webhook'),

    # KPay redirect landing (user comes back here; we re-check and redirect nicely)
    path('kpay/return/', kpay_return, name='kpay_return'),
] + static(settings.STATIC_URL, document_root=settings.STATIC_ROOT) + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
