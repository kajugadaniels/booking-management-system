from functools import wraps
from django.shortcuts import redirect
from django.contrib.auth import logout
from partner.models import Partner as PartnerUser
from django.contrib.auth.decorators import login_required

def partner_required(view_func):
    """
    Ensures the user is logged in *and* is a PartnerUser.
    """
    @wraps(view_func)
    @login_required(login_url='partners:getLogin')
    def _wrapped(request, *args, **kwargs):
        if not isinstance(request.user, PartnerUser):
            logout(request)
            return redirect('partners:getLogin')
        return view_func(request, *args, **kwargs)
    return _wrapped

def car_owner_required(view_func):
    """
    Only logged-in PartnerUsers with role='car_owner' may access.
    """
    @wraps(view_func)
    @partner_required
    def _wrapped(request, *args, **kwargs):
        if request.user.role != 'car_owner':
            # you could raise PermissionDenied if you prefer
            logout(request)
            return redirect('partners:getLogin')
        return view_func(request, *args, **kwargs)
    return _wrapped

def hotel_partner_required(view_func):
    """
    Only logged-in PartnerUsers with role='hotel' may access.
    """
    @wraps(view_func)
    @partner_required
    def _wrapped(request, *args, **kwargs):
        if request.user.role != 'hotel':
            logout(request)
            return redirect('partners:getLogin')
        return view_func(request, *args, **kwargs)
    return _wrapped
