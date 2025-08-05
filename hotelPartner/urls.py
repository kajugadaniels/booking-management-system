from hotelPartner.views import *
from django.conf import settings
from django.urls import path, re_path
from django.conf.urls.static import static

app_name = 'hotelPartner'

urlpatterns = [
    path('dashboard/', dashboard, name="dashboard"),

    path('hotels/', getHotels, name="getHotels"),
    path('hotel/add/', addHotel, name="addHotel"),
    path('hotel/<int:hotel_id>/', showHotel, name="showHotel"),
    path('hotel/<int:hotel_id>/edit/', editHotel, name="editHotel"),
    path('hotel/<int:hotel_id>/delete/', deleteHotel, name="deleteHotel"),

    path('rooms/', getRooms, name="getRooms"),
    path('room/add/', addRoom, name="addRoom"),
    path('room/<int:room_id>/', showRoom, name="showRoom"),
    path('room/<int:room_id>/edit/', editRoom, name="editRoom"),
    path('room/<int:room_id>/delete/', deleteRoom, name="deleteRoom"),

    path('bookings/', getBookings, name="getBookings"),
    path('booking/<int:booking_id>/', bookingDetail, name='bookingDetail'),
    path('booking/<int:booking_id>/approve/', bookingApprove, name='bookingApprove'),

    path('payments/', getPayments, name="getPayments"),
] + static(settings.STATIC_URL, document_root=settings.STATIC_ROOT) + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)