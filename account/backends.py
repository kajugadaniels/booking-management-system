from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend

class UserOnlyBackend(ModelBackend):
    """
    Authenticates ONLY accounts with role='User' and not staff/superuser.
    Intended for the 'account' portal.
    """
    def authenticate(self, request, username=None, password=None, **kwargs):
        User = get_user_model()

        # Support email-based login (USERNAME_FIELD = 'email')
        if username is None:
            username = kwargs.get(User.USERNAME_FIELD)

        if not username or not password:
            return None

        try:
            user = User.objects.get(email__iexact=username)
        except User.DoesNotExist:
            return None

        if not user.check_password(password):
            return None

        # Must be active, not staff/superuser, and role must be 'User'
        if not user.is_active:
            return None
        if user.is_staff or user.is_superuser:
            return None
        if getattr(user, "role", None) != "User":
            return None

        return user
