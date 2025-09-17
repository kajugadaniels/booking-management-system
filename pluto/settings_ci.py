from .settings import *

DEBUG = False
SECRET_KEY = "ci-only-secret"
ALLOWED_HOSTS = ["*"]

# Use sqlite in CI to avoid provisioning a DB
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "ci.sqlite3",
    }
}

# Fast email backend
EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
