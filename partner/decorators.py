from django.contrib.auth.decorators import user_passes_test
from django.shortcuts import redirect

def hotel_required(view_func):
    return user_passes_test(
        lambda u: getattr(u, 'role', None) == 'hotel',
        login_url='partners:getLogin'
    )(view_func)

def car_owner_required(view_func):
    return user_passes_test(
        lambda u: getattr(u, 'role', None) == 'car_owner',
        login_url='partners:getLogin'
    )(view_func)
