import logging
import threading
from django.core.mail import EmailMultiAlternatives, get_connection
from django.conf import settings

logger = logging.getLogger(__name__)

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

def send_html_email_async(subject: str, html_content: str, recipients: list, from_email: str = None):
    """
    Send HTML email asynchronously in a background thread.
    Uses Django's email backend configured in settings and respects EMAIL_TIMEOUT.
    """
    from_email = from_email or getattr(settings, "DEFAULT_FROM_EMAIL", None) or settings.EMAIL_HOST_USER

    def _send():
        try:
            # get_connection can accept timeout in newer Django versions; this will fall back to default if not supported
            conn_kwargs = {}
            # Attempt to pass timeout if present
            timeout = getattr(settings, "EMAIL_TIMEOUT", None)
            if timeout is not None:
                conn_kwargs["timeout"] = timeout

            connection = get_connection(**conn_kwargs)
            msg = EmailMultiAlternatives(
                subject=subject,
                body="",  # plain text fallback (empty); we attach html alternative below
                from_email=from_email,
                to=list(recipients),
                connection=connection
            )
            msg.attach_alternative(html_content, "text/html")
            msg.send(fail_silently=False)
            logger.info("Sent email '%s' to %s", subject, recipients)
        except Exception as e:
            logger.exception("Failed to send email '%s' to %s: %s", subject, recipients, str(e))

    # Fire-and-forget background thread (daemon so it won't block shutdown)
    thread = threading.Thread(target=_send, daemon=True)
    thread.start()