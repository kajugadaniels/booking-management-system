import threading
from django.core.mail import EmailMultiAlternatives, get_connection
from django.conf import settings

def _send_html_email(subject: str, html_body: str, recipients: list[str]) -> None:
    try:
        connection = get_connection(
            host=getattr(settings, "EMAIL_HOST", None),
            port=getattr(settings, "EMAIL_PORT", None),
            username=getattr(settings, "EMAIL_HOST_USER", None),
            password=getattr(settings, "EMAIL_HOST_PASSWORD", None),
            use_tls=getattr(settings, "EMAIL_USE_TLS", True),
            use_ssl=getattr(settings, "EMAIL_USE_SSL", False),
            timeout=getattr(settings, "EMAIL_TIMEOUT", 10),
        )
        msg = EmailMultiAlternatives(
            subject=subject,
            body="",  # plain text optional
            from_email=getattr(settings, "DEFAULT_FROM_EMAIL", settings.EMAIL_HOST_USER),
            to=recipients,
            connection=connection,
        )
        msg.attach_alternative(html_body, "text/html")
        msg.send(fail_silently=True)
    except Exception:
        # In production you'd log this (Sentry/LOGGING). We keep it silent to avoid blocking the request.
        pass

def send_html_email_async(subject: str, html_body: str, recipients: list[str]) -> None:
    t = threading.Thread(target=_send_html_email, args=(subject, html_body, recipients), daemon=True)
    t.start()
