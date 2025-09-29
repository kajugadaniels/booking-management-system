import os
from pathlib import Path
from dotenv import load_dotenv
from ast import literal_eval

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent

# --- Helpers ---
def env_bool(key: str, default: bool = False) -> bool:
    v = os.getenv(key)
    if v is None:
        return default
    v = str(v).strip().lower()
    return v in ("1", "true", "yes", "on")

def env_list(key: str, default=None, sep=","):
    raw = os.getenv(key)
    if not raw:
        return default or []
    return [x.strip() for x in raw.split(sep) if x.strip()]

def env_default(key: str, default: str = "") -> str:
    return os.getenv(key, default).strip()

# --- Core ---
SECRET_KEY = env_default("SECRET_KEY", "change-me-in-env")
DEBUG = env_bool("DEBUG", True)

ALLOWED_HOSTS = env_list("ALLOWED_HOSTS", ["*"])
CSRF_TRUSTED_ORIGINS = [o if "://" in o else f"https://{o}" for o in env_list("CSRF_TRUSTED_ORIGINS", [])]
SITE_URL = env_default("SITE_URL", "")

INSTALLED_APPS = [
    "jazzmin",
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",

    # Third party
    "django.contrib.humanize",
    "whitenoise.runserver_nostatic",

    # Custom apps
    "car",
    "base",
    "user",
    "hotel",
    "plane",
    "account",
    "payment",
    "partner",
    "carPartner",
    "hotelPartner",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "pluto.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "pluto.wsgi.application"

# --- Database ---
# if env_default("DJANGO_DB", "").lower() == "mysql":
#     DATABASES = {
#         "default": {
#             "ENGINE": "django.db.backends.mysql",
#             "NAME": env_default("MYSQL_DB"),
#             "USER": env_default("MYSQL_USER"),
#             "PASSWORD": env_default("MYSQL_PASSWORD"),
#             "HOST": env_default("MYSQL_HOST", "127.0.0.1"),
#             "PORT": env_default("MYSQL_PORT", "3306"),
#         }
#     }
# else:
#     DATABASES = {
#         "default": {
#             "ENGINE": "django.db.backends.postgresql",
#             "NAME": env_default("POSTGRES_DB"),
#             "USER": env_default("POSTGRES_USER"),
#             "PASSWORD": env_default("POSTGRES_PASSWORD"),
#             "HOST": env_default("POSTGRES_HOST", "127.0.0.1"),
#             "PORT": env_default("POSTGRES_PORT", "5432"),
#         }
#     }

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": env_default("POSTGRES_DB"),
        "USER": env_default("POSTGRES_USER"),
        "PASSWORD": env_default("POSTGRES_PASSWORD"),
        "HOST": env_default("POSTGRES_HOST", "127.0.0.1"),
        "PORT": env_default("POSTGRES_PORT", "5432"),
    }
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

# --- Static/Media ---
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = (BASE_DIR / "static",)

MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

STATICFILES_STORAGE = "whitenoise.storage.CompressedManifestStaticFilesStorage"
WHITENOISE_AUTOREFRESH = DEBUG

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

CORS_ALLOW_ALL_ORIGINS = True
AUTH_USER_MODEL = "account.User"

# --- Email ---
EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
EMAIL_HOST = env_default("EMAIL_HOST", "smtp.gmail.com")
EMAIL_PORT = int(env_default("EMAIL_PORT", "587"))
EMAIL_USE_TLS = env_bool("EMAIL_USE_TLS", True)
EMAIL_HOST_USER = env_default("EMAIL_HOST_USER")
EMAIL_HOST_PASSWORD = env_default("EMAIL_HOST_PASSWORD")

# --- Jazzmin (unchanged mostly) ---
JAZZMIN_SETTINGS = {
    "site_title": "Pluto",
    "site_header": "Pluto",
    "site_brand": "Pluto",
    "welcome_sign": "Pluto Welcome Admin",
    "show_sidebar": True,
    "navigation_expanded": True,
    "icons": {"auth": "fas fa-users-cog", "auth.user": "fas fa-user", "auth.Group": "fas fa-users"},
    "custom_css": "css/jazzmin.css",
    "custom_js": None,
    "navbar_fixed": True,
    "layout_boxed": False,
    "footer_fixed": True,
    "sidebar_fixed": True,
    "sidebar_nav_small_text": False,
    "sidebar_disable_expand": False,
    "sidebar_nav_child_indent": False,
    "sidebar_nav_compact_style": False,
    "sidebar_nav_legacy_style": True,
    "sidebar_nav_flat_style": False,
    "theme": "simplex",
    "show_ui_builder": True,
    "changeform_format": "horizontal_tabs",
    "changeform_format_overrides": {"auth.user": "collapsible", "auth.group": "vertical_tabs"},
    "related_modal_active": False,
}

# --- Logging (surface payment/KPay logs) ---
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler", "level": "INFO"}},
    "root": {"handlers": ["console"], "level": "INFO"},
    "loggers": {
        "django": {"handlers": ["console"], "level": "ERROR", "propagate": True},
        "payment": {"handlers": ["console"], "level": "INFO", "propagate": False},
    },
}

AUTHENTICATION_BACKENDS = [
    "django.contrib.auth.backends.ModelBackend",
    "partner.backends.PartnerBackend",
]

# Upload limits (Dropzone/base64 friendly)
DATA_UPLOAD_MAX_MEMORY_SIZE = int(env_default("DATA_UPLOAD_MAX_MEMORY_SIZE", "104857600"))
FILE_UPLOAD_MAX_MEMORY_SIZE = int(env_default("FILE_UPLOAD_MAX_MEMORY_SIZE", "10485760"))
DATA_UPLOAD_MAX_NUMBER_FIELDS = int(env_default("DATA_UPLOAD_MAX_NUMBER_FIELDS", "10000"))
# FILE_UPLOAD_TEMP_DIR = env_default("FILE_UPLOAD_TEMP_DIR", str(BASE_DIR / "tmp"))

# --- KPay config (now purely env-driven) ---
KPAY_BASE_URL = env_default("KPAY_BASE_URL", "https://pay.esicia.rw").rstrip("/")
KPAY_USERNAME = env_default("KPAY_USERNAME")
KPAY_PASSWORD = env_default("KPAY_PASSWORD")
KPAY_RETAILER_ID = env_default("KPAY_RETAILER_ID")
KPAY_CNUMBER = env_default("KPAY_CNUMBER")
KPAY_RETURL = env_default("KPAY_RETURL", f"{SITE_URL}/payment/kpay/webhook/")
KPAY_REDIRECT_URL = env_default("KPAY_REDIRECT_URL", f"{SITE_URL}/payment/kpay/redirect/")
KPAY_CONNECT_TIMEOUT = float(env_default("KPAY_CONNECT_TIMEOUT", "5"))
KPAY_READ_TIMEOUT = float(env_default("KPAY_READ_TIMEOUT", "20"))
KPAY_LOGO_URL = env_default("KPAY_LOGO_URL", "")

# --- Security hardening for production ---
if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = True
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = int(env_default("SECURE_HSTS_SECONDS", "31536000"))
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True
