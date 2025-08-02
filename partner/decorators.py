import jwt, datetime
from functools import wraps
from django.conf import settings
from django.shortcuts import redirect
from partner.utils import decode_partner_token
from django.core.exceptions import PermissionDenied

def _get_partner_from_cookie(request):
    token = request.COOKIES.get('partner_token')
    return decode_partner_token(token) if token else None

def partner_required(view_func):
    """
    Ensures there is a valid Partner JWT in cookies.
    Attaches `request.partner` or redirects to login.
    """
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        partner = _get_partner_from_cookie(request)
        if not partner:
            return redirect('partners:getLogin')
        request.partner = partner
        return view_func(request, *args, **kwargs)
    return _wrapped

def car_owner_required(view_func):
    """
    Like partner_required, but also enforces role == 'car_owner'.
    """
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        partner = _get_partner_from_cookie(request)
        if not partner:
            return redirect('partners:getLogin')
        if partner.role != 'car_owner':
            raise PermissionDenied("Only Car Owners may access this page.")
        request.partner = partner
        return view_func(request, *args, **kwargs)
    return _wrapped

def hotel_partner_required(view_func):
    """
    Like partner_required, but also enforces role == 'hotel'.
    """
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        partner = _get_partner_from_cookie(request)
        if not partner:
            return redirect('partners:getLogin')
        if partner.role != 'hotel':
            raise PermissionDenied("Only Hotel partners may access this page.")
        request.partner = partner
        return view_func(request, *args, **kwargs)
    return _wrapped
