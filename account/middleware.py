from typing import Callable
from django.contrib import messages
from django.shortcuts import redirect
from django.contrib.auth import logout
from django.http import HttpRequest, HttpResponse

class ForceLogoutNonUserMiddleware:
    """
    If someone is authenticated on the public site but their role != 'User' OR they are superuser,
    force-logout and send them to the login page with a friendly message.

    Exemptions:
      - Admin and auth routes (to avoid loops and keep Django admin usable)
      - Static/media
      - Partner area (separate auth flow)
    """

    EXEMPT_PREFIXES = (
        "/admin",         # Django admin
        "/auth",          # account auth routes (login, logout, register, reset)
        "/static", "/media",
        "/partners",      # partner auth & dashboard
        "/partner",       # if you also use /partner*
    )

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        path = request.path or "/"
        # Skip exempt paths
        if any(path.startswith(p) for p in self.EXEMPT_PREFIXES):
            return self.get_response(request)

        user = getattr(request, "user", None)
        if user and user.is_authenticated:
            role = getattr(user, "role", None)
            # If NOT a plain end user or is superuser, auto-logout on public pages
            if role != "User" or user.is_superuser:
                logout(request)
                messages.error(request, "Access denied: this portal is for end users only.")
                return redirect("auth:getLogin")

        return self.get_response(request)
