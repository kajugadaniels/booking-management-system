from django.conf import settings
from django.contrib.sessions.middleware import SessionMiddleware

class PathScopedSessionMiddleware(SessionMiddleware):
    """
    Use different session cookies depending on the request path so you can be
    logged into /admin (Admin) and the public site (User) at the same time.
    Optionally supports a partners area with its own cookie.

    IMPORTANT:
    - Keep this middleware in place of Django's SessionMiddleware.
    - It MUST appear before AuthenticationMiddleware in MIDDLEWARE.
    """

    def _cookie_name(self, request):
        path = (request.path or "").lower()

        admin_prefix = getattr(settings, "ADMIN_PATH_PREFIX", "/admin").lower()
        partner_prefixes = [p.lower() for p in getattr(settings, "PARTNER_PATH_PREFIXES", ["/partners", "/partner"])]

        if path.startswith(admin_prefix):
            return getattr(settings, "ADMIN_SESSION_COOKIE_NAME", settings.SESSION_COOKIE_NAME)
        if any(path.startswith(p) for p in partner_prefixes):
            return getattr(settings, "PARTNER_SESSION_COOKIE_NAME", settings.SESSION_COOKIE_NAME)
        return getattr(settings, "USER_SESSION_COOKIE_NAME", settings.SESSION_COOKIE_NAME)

    def process_request(self, request):
        cookie_name = self._cookie_name(request)
        request._session_cookie_name = cookie_name
        session_key = request.COOKIES.get(cookie_name)
        request.session = self.SessionStore(session_key)

    def process_response(self, request, response):
        cookie_name = getattr(request, "_session_cookie_name", settings.SESSION_COOKIE_NAME)

        try:
            accessed = request.session.accessed
            modified = request.session.modified
            empty = request.session.is_empty()
        except AttributeError:
            return response

        if not accessed:
            return response

        if settings.SESSION_SAVE_EVERY_REQUEST:
            modified = True

        if empty:
            if cookie_name in request.COOKIES:
                response.delete_cookie(
                    cookie_name,
                    path=settings.SESSION_COOKIE_PATH,
                    domain=settings.SESSION_COOKIE_DOMAIN,
                    samesite=settings.SESSION_COOKIE_SAMESITE,
                )
        else:
            request.session.save()
            response.set_cookie(
                cookie_name,
                request.session.session_key,
                max_age=settings.SESSION_COOKIE_AGE,
                expires=None,
                path=settings.SESSION_COOKIE_PATH,
                domain=settings.SESSION_COOKIE_DOMAIN,
                secure=settings.SESSION_COOKIE_SECURE,
                httponly=settings.SESSION_COOKIE_HTTPONLY,
                samesite=settings.SESSION_COOKIE_SAMESITE,
            )
        return response
