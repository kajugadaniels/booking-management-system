from partner.views import *
from django.conf import settings
from django.urls import path, re_path
from django.conf.urls.static import static

app_name = 'partners'

urlpatterns = [
    path('register/', getRegister, name="getRegister"),
    path('login/', getLogin, name="getLogin"),
    path('logout/', logoutUser, name="getLogout"),

    path('profile/edit/', editProfile, name="editProfile"),

    path('profile/change-password/', changePassword, name="changePassword"),

    path('forget-password/', forgetPassword, name="forgetPassword"),
    path('reset-password/<str:email>/', resetPassword, name="resetPassword"),
] + static(settings.STATIC_URL, document_root=settings.STATIC_ROOT) + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)