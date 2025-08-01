from partner.views import *
from django.conf import settings
from django.urls import path, re_path
from django.conf.urls.static import static

app_name = 'partners'

urlpatterns = [
    path('auth/register/', getRegister, name="getRegister"),
    path('auth/login/', getLogin, name="getLogin"),
    path('auth/logout/', logoutUser, name="getLogout"),
] + static(settings.STATIC_URL, document_root=settings.STATIC_ROOT) + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)