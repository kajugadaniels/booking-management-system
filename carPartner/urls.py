from carPartner.views import *
from django.conf import settings
from django.urls import path, re_path
from django.conf.urls.static import static

app_name = 'carPartner'

urlpatterns = [
    path('dashboard/', dashboard, name="dashboard"),

    path('cars/', getCars, name="getCars"),
    path('car/add/', addCar, name="addCar"),
    path('cars/<int:car_id>/', showCar, name='showCar'),
    path('car/<int:car_id>/edit/', editCar, name="editCar"),
    path('car/<int:car_id>/delete/', deleteCar, name="deleteCar"),

    path('bookings/', getBookings, name="getBookings"),
    path('booking/<int:booking_id>/', bookingDetail, name='bookingDetail'),
    path('booking/<int:booking_id>/approve/', bookingApprove, name='bookingApprove'),

    path('payments/', getPayments, name="getPayments"),
] + static(settings.STATIC_URL, document_root=settings.STATIC_ROOT) + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)