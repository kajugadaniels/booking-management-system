from partner.models import *
from django.contrib.auth.backends import BaseBackend

class PartnerBackend(BaseBackend):
    """
    Authentication backend for Partner model.
    Allows logging in with email & password.
    """
    def authenticate(self, request, email=None, password=None, **kwargs):
        try:
            partner = Partner.objects.get(email=email)
        except Partner.DoesNotExist:
            return None
        if partner.check_password(password) and self.user_can_authenticate(partner):
            return partner
        return None

    def get_user(self, user_id):
        try:
            return Partner.objects.get(pk=user_id)
        except Partner.DoesNotExist:
            return None

    def user_can_authenticate(self, user):
        return getattr(user, 'is_active', False)
