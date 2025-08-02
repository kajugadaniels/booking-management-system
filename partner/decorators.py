from functools import wraps
from django.core.exceptions import PermissionDenied
from django.contrib.auth.decorators import login_required

def role_required(role):
    """
    Decorator factory: ensures the logged-in partner has the given role,
    else raises PermissionDenied (HTTP 403).
    """
    def decorator(view_func):
        @login_required(login_url='partners:getLogin')
        @wraps(view_func)
        def _wrapped(request, *args, **kwargs):
            if getattr(request.user, 'role', None) != role:
                raise PermissionDenied
            return view_func(request, *args, **kwargs)
        return _wrapped
    return decorator

# Concrete decorators
hotel_required     = role_required('hotel')
car_owner_required = role_required('car_owner')
