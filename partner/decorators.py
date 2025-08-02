from functools import wraps
from django.shortcuts import redirect
from partner.utils import decode_partner_token

def partner_required(view_func):
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        token = request.COOKIES.get('partner_token')
        partner = decode_partner_token(token) if token else None
        if not partner:
            return redirect('partners:getLogin')
        request.partner = partner
        return view_func(request, *args, **kwargs)
    return _wrapped
