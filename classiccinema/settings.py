"""Django settings for the ClassicCinema project.
The secret values come from the .env file next to manage.py (python-dotenv). Copy .env.example to .env and fill it."""
import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def env_bool(name: str, default: bool = False) -> bool:
    return os.environ.get(name, str(default)).strip().lower() in ("1", "true", "yes", "on")


# Development settings. Change the key and turn DEBUG off before publishing the site.
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "django-insecure-only-for-local-development")
DEBUG = env_bool("DJANGO_DEBUG", True)
ALLOWED_HOSTS = [h.strip() for h in os.environ.get("DJANGO_ALLOWED_HOSTS", "127.0.0.1,localhost").split(",") if h.strip()]
ALLOWED_HOSTS += ["testserver"]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "storages",  # django-storages: the uploads on a cloud provider (Cloudflare R2 / S3), see MEDIA_STORAGE
    "main",      # home page, base.html, nav + footer, the CSS
    "movies",    # movies, their gallery images and reviews
    "actors",    # actors
    "bookings",  # cinemas, halls, showtimes, bookings and the 3D hall
    "branches",  # branch accounts: each branch sees its own sales and bookings and adds halls
    "food",      # the snack menu (popcorn, drinks, snacks, sweets) and the deals
    "accounts",  # sign up, log in, profiles, favorites, bookmarks, the Editors / Moderators groups (keep it last)
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",          # serves the static files (CSS, JS, 3D) when DEBUG is off
    "django.contrib.sessions.middleware.SessionMiddleware",
    "main.middleware.LanguageMiddleware",                  # Arabic or English, from the visitor's cookie
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "accounts.middleware.ScannerOnlyMiddleware",            # door staff only see the ticket scanner
    "branches.middleware.BranchOnlyMiddleware",             # branch accounts only see their branch's pages
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "classiccinema.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "django.template.context_processors.i18n",  # LANGUAGE_CODE and LANGUAGE_BIDI (right to left)
                "main.context_processors.menu",       # the categories in the navigation bar
            ],
        },
    },
]

WSGI_APPLICATION = "classiccinema.wsgi.application"

# The database:
#   DEBUG=True (developing)                   -> SQLite, a single file: db.sqlite3 next to manage.py
#   DEBUG=False with DATABASE_URL (the server) -> PostgreSQL (on Railway: DATABASE_URL = ${{Postgres.DATABASE_URL}})
# The server's database starts empty: the start command in railway.json runs migrate and the seed commands.
DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()
if not DEBUG and DATABASE_URL:
    from urllib.parse import unquote, urlparse  # noqa: E402
    _db = urlparse(DATABASE_URL)                # postgresql://USER:PASSWORD@HOST:PORT/NAME
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": _db.path.lstrip("/"),
            "USER": unquote(_db.username or ""),
            "PASSWORD": unquote(_db.password or ""),
            "HOST": _db.hostname,
            "PORT": _db.port or 5432,
            "CONN_MAX_AGE": 60,                 # keep the connection for a minute instead of opening one per request
            "CONN_HEALTH_CHECKS": True,
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
            # IMMEDIATE: a transaction takes SQLite's write lock when it starts, so two payments for the same seats
            # wait for each other instead of failing with "database is locked" (PostgreSQL uses row locks).
            "OPTIONS": {"transaction_mode": "IMMEDIATE", "timeout": 20},
        }
    }

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# Languages: Arabic (right to left, the default) and English. The visitor's choice is kept in a cookie
# (main/middleware.py). The translations are in locale/ar/LC_MESSAGES/django.po (compiled to django.mo).
import sys  # noqa: E402
RUNNING_TESTS = len(sys.argv) > 1 and sys.argv[1] == "test"
LANGUAGE_CODE = "en" if RUNNING_TESTS else "ar"    # the tests check the English texts
LANGUAGES = [("ar", "العربية"), ("en", "English")]
LOCALE_PATHS = [BASE_DIR / "locale"]
LANGUAGE_COOKIE_NAME = "language"
LANGUAGE_COOKIE_AGE = 365 * 24 * 60 * 60
TIME_ZONE = "Asia/Riyadh"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"      # python manage.py collectstatic copies every static file here (for the server)

# Uploaded files (featured images, gallery images, avatars) are saved in the "media" folder
MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"

# Where the uploads go (posters, gallery, actors, the menu, profile photos, trailers): MEDIA_STORAGE in .env
#   "s3"         -> django-storages (S3 backend) on Cloudflare R2, or any S3 provider (Amazon S3, Backblaze B2 ...)
#   "cloudinary" -> Cloudinary's CDN (main/storage.py)
#   "local"      -> the media/ folder
#   empty        -> automatic: s3 when its keys are set, else cloudinary when CLOUDINARY_URL is set, else local
# The tests always use the local folder (a temporary one).

# Cloudinary: CLOUDINARY_URL = cloudinary://<api key>:<api secret>@<cloud name> (Cloudinary dashboard > API Keys)
CLOUDINARY_URL = "" if RUNNING_TESTS else os.environ.get("CLOUDINARY_URL", "").strip()
CLOUDINARY_FOLDER = os.environ.get("CLOUDINARY_FOLDER", "classiccinema").strip("/ ") or "classiccinema"

# django-storages (S3 API). For Cloudflare R2 (R2 > Manage API tokens):
#   AWS_S3_ENDPOINT_URL = https://<account id>.r2.cloudflarestorage.com, AWS_S3_REGION_NAME = auto
#   AWS_S3_CUSTOM_DOMAIN = the bucket's public address (pub-xxxx.r2.dev or your own domain), without https://
# Without a public address the links are signed and work for one hour (AWS_QUERYSTRING_EXPIRE).
AWS_ACCESS_KEY_ID = os.environ.get("AWS_ACCESS_KEY_ID", "").strip()
AWS_SECRET_ACCESS_KEY = os.environ.get("AWS_SECRET_ACCESS_KEY", "").strip()
AWS_STORAGE_BUCKET_NAME = os.environ.get("AWS_STORAGE_BUCKET_NAME", "").strip()
AWS_S3_ENDPOINT_URL = os.environ.get("AWS_S3_ENDPOINT_URL", "").strip() or None      # empty = Amazon S3 itself
AWS_S3_REGION_NAME = os.environ.get("AWS_S3_REGION_NAME", "auto").strip() or None
AWS_S3_CUSTOM_DOMAIN = os.environ.get("AWS_S3_CUSTOM_DOMAIN", "").strip().removeprefix("https://").strip("/") or None
AWS_LOCATION = os.environ.get("AWS_LOCATION", "classiccinema").strip("/ ")             # a folder inside the bucket
AWS_QUERYSTRING_EXPIRE = int(os.environ.get("AWS_QUERYSTRING_EXPIRE", "3600"))
S3_READY = bool(AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY and AWS_STORAGE_BUCKET_NAME)

MEDIA_STORAGE = os.environ.get("MEDIA_STORAGE", "").strip().lower()
if RUNNING_TESTS:
    MEDIA_STORAGE = "local"
elif MEDIA_STORAGE not in ("s3", "cloudinary", "local"):
    MEDIA_STORAGE = "s3" if S3_READY else "cloudinary" if CLOUDINARY_URL else "local"
elif MEDIA_STORAGE == "s3" and not S3_READY:
    from django.core.exceptions import ImproperlyConfigured  # noqa: E402
    raise ImproperlyConfigured("MEDIA_STORAGE=s3 needs AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY and "
                               "AWS_STORAGE_BUCKET_NAME in .env (R2 > Manage API tokens).")
elif MEDIA_STORAGE == "cloudinary" and not CLOUDINARY_URL:
    from django.core.exceptions import ImproperlyConfigured  # noqa: E402
    raise ImproperlyConfigured("MEDIA_STORAGE=cloudinary needs CLOUDINARY_URL in .env.")


def media_storage() -> dict:
    if MEDIA_STORAGE == "s3":
        from botocore.config import Config
        return {
            "BACKEND": "storages.backends.s3.S3Storage",
            "OPTIONS": {
                "access_key": AWS_ACCESS_KEY_ID, "secret_key": AWS_SECRET_ACCESS_KEY,
                "bucket_name": AWS_STORAGE_BUCKET_NAME, "endpoint_url": AWS_S3_ENDPOINT_URL,
                "region_name": AWS_S3_REGION_NAME, "signature_version": "s3v4",
                "location": AWS_LOCATION,
                "custom_domain": AWS_S3_CUSTOM_DOMAIN,
                "querystring_auth": not AWS_S3_CUSTOM_DOMAIN,      # public address: plain links; private: signed links
                "querystring_expire": AWS_QUERYSTRING_EXPIRE,
                "default_acl": None,                               # R2 has no ACLs: the bucket decides who can read
                "file_overwrite": False,                           # same name again -> a new name, nothing is lost
                # every upload has a new name, so browsers can keep the files for a year
                "object_parameters": {"CacheControl": "public, max-age=31536000, immutable"},
                # checksums only when the provider asks for them (R2 / B2 don't support all of boto3's new ones)
                "client_config": Config(request_checksum_calculation="when_required",
                                        response_checksum_validation="when_required",
                                        retries={"max_attempts": 3, "mode": "standard"}),
            },
        }
    if MEDIA_STORAGE == "cloudinary":
        return {"BACKEND": "main.storage.CloudinaryStorage"}
    return {"BACKEND": "django.core.files.storage.FileSystemStorage"}


STORAGES = {
    "default": media_storage(),
    # WhiteNoise: the static files compressed (gzip / brotli) and served by Django itself, no separate web server
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedStaticFilesStorage"},
}
if CLOUDINARY_URL:
    import cloudinary  # noqa: E402
    os.environ["CLOUDINARY_URL"] = CLOUDINARY_URL
    cloudinary.reset_config()
    cloudinary.config(secure=True)

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Accounts: where @login_required sends visitors, and where to go after logging in / out
LOGIN_URL = "accounts:login"
LOGIN_REDIRECT_URL = "accounts:profile"
LOGOUT_REDIRECT_URL = "main:home"

# CSRF: every POST form has {% csrf_token %}; the cookie is not readable by JavaScript.
# (The snacks page sends the token from the form itself, not from the cookie.)
CSRF_COOKIE_HTTPONLY = True
SESSION_COOKIE_HTTPONLY = True
CSRF_COOKIE_SECURE = SESSION_COOKIE_SECURE = not DEBUG
# On Railway the visitor talks https to Railway's proxy, and the proxy talks http to the app: this header tells
# Django the real visit was https (for the secure cookies and the https links, like the Moyasar callback).
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
CSRF_FAILURE_VIEW = "main.views.csrf_failure"

# ---------------------------------------------------------------- email (Gmail SMTP: the e-tickets and the password codes)
# Gmail: SMTP_USER is your Gmail address, SMTP_PASSWORD is a Google "App Password" (16 letters, not your normal password).
# OTP_LOG_TO_CONSOLE=True prints the emails in the terminal instead of sending them (for testing without Gmail).
# On the server (Railway blocks SMTP on its free plans): the Mailjet API over HTTPS, see main/mail_api.py.
#   MAILJET_API_KEY / MAILJET_SECRET_KEY set -> Mailjet; otherwise Gmail SMTP; neither (or OTP_LOG_TO_CONSOLE) -> console.
SMTP_USER = os.environ.get("SMTP_USER", "")
SMTP_PASSWORD = os.environ.get("SMTP_PASSWORD", "")
MAILJET_API_KEY = os.environ.get("MAILJET_API_KEY", "").strip()
MAILJET_SECRET_KEY = os.environ.get("MAILJET_SECRET_KEY", "").strip()
if env_bool("OTP_LOG_TO_CONSOLE", False):
    EMAIL_PROVIDER = "console"
elif MAILJET_API_KEY and MAILJET_SECRET_KEY:
    EMAIL_PROVIDER = "mailjet"
elif SMTP_USER and SMTP_PASSWORD:
    EMAIL_PROVIDER = "smtp"
else:
    EMAIL_PROVIDER = "console"
EMAIL_LOG_TO_CONSOLE = EMAIL_PROVIDER == "console"
EMAIL_BACKEND = {
    "console": "django.core.mail.backends.console.EmailBackend",
    "mailjet": "main.mail_api.MailjetEmailBackend",
    "smtp": "django.core.mail.backends.smtp.EmailBackend",
}[EMAIL_PROVIDER]
EMAIL_HOST = os.environ.get("SMTP_HOST", "smtp.gmail.com")
EMAIL_PORT = int(os.environ.get("SMTP_PORT", "587"))
EMAIL_USE_TLS = True
EMAIL_HOST_USER = SMTP_USER
EMAIL_HOST_PASSWORD = SMTP_PASSWORD
EMAIL_TIMEOUT = 20
# The sender. With Mailjet it must be an address verified in Mailjet (Account settings > Sender addresses).
DEFAULT_FROM_EMAIL = os.environ.get("DEFAULT_FROM_EMAIL") or (f"ClassicCinema <{SMTP_USER}>" if SMTP_USER else "ClassicCinema <no-reply@classiccinema.local>")
# Railway gives every service a public address (RAILWAY_PUBLIC_DOMAIN, set by Railway after "Generate Domain"):
# it is the site's address when SITE_URL is not set, so the host, the forms (CSRF) and the email links all work.
RAILWAY_PUBLIC_DOMAIN = os.environ.get("RAILWAY_PUBLIC_DOMAIN", "").strip()
SITE_URL = (os.environ.get("SITE_URL", "").strip()
            or (f"https://{RAILWAY_PUBLIC_DOMAIN}" if RAILWAY_PUBLIC_DOMAIN else "http://127.0.0.1:8000"))  # the email links

# The site can be opened at SITE_URL too (for example a Cloudflare / ngrok tunnel to test on a phone): allow its host,
# and trust its https:// origin for forms (the tunnel talks to runserver over http, so Django must be told).
from urllib.parse import urlparse as _urlparse  # noqa: E402
_site = _urlparse(SITE_URL)
if _site.hostname and _site.hostname not in ALLOWED_HOSTS:
    ALLOWED_HOSTS.append(_site.hostname)
CSRF_TRUSTED_ORIGINS = [o.strip() for o in os.environ.get("DJANGO_CSRF_TRUSTED_ORIGINS", "").split(",") if o.strip()]
if _site.scheme == "https" and _site.netloc:
    CSRF_TRUSTED_ORIGINS.append(f"https://{_site.netloc}")
# While developing (DEBUG), any Cloudflare quick tunnel works without editing .env each time its address changes.
if DEBUG:
    ALLOWED_HOSTS.append(".trycloudflare.com")
    CSRF_TRUSTED_ORIGINS.append("https://*.trycloudflare.com")

# ---------------------------------------------------------------- Moyasar (the payment gateway)
# Test (sandbox) keys start with pk_test_ / sk_test_, live keys with pk_live_ / sk_live_. Moving to production means
# changing these values in .env, not the code. The secret key and the webhook secret are only used by the server:
# they are never put in a page, a cookie or a JSON response.
MOYASAR_PUBLISHABLE_KEY = os.environ.get("MOYASAR_PUBLISHABLE_KEY", "").strip()
MOYASAR_SECRET_KEY = os.environ.get("MOYASAR_SECRET_KEY", "").strip()
MOYASAR_WEBHOOK_SECRET = os.environ.get("MOYASAR_WEBHOOK_SECRET", "").strip()
MOYASAR_API_URL = os.environ.get("MOYASAR_API_URL", "https://api.moyasar.com/v1").rstrip("/")
MOYASAR_FORM_VERSION = os.environ.get("MOYASAR_FORM_VERSION", "1.15.0")
# creditcard, applepay, stcpay (Apple Pay and STC Pay must also be turned on in the Moyasar dashboard)
MOYASAR_METHODS = [m.strip() for m in os.environ.get("MOYASAR_METHODS", "creditcard").split(",") if m.strip()]
MOYASAR_SUPPORTED_NETWORKS = [n.strip() for n in os.environ.get("MOYASAR_SUPPORTED_NETWORKS", "mada,visa,mastercard").split(",") if n.strip()]
MOYASAR_TIMEOUT = int(os.environ.get("MOYASAR_TIMEOUT", "15"))
CURRENCY = "SAR"
# How long the chosen seats are held for the customer while they pay
BOOKING_HOLD_MINUTES = int(os.environ.get("BOOKING_HOLD_MINUTES", "15"))
# Ticket check-in at the hall entrance: a ticket is let in from CHECKIN_OPENS_MINUTES before the show
# until CHECKIN_CLOSES_MINUTES after it starts. Outside that time the scanner refuses it.
CHECKIN_OPENS_MINUTES = int(os.environ.get("CHECKIN_OPENS_MINUTES", "60"))
CHECKIN_CLOSES_MINUTES = int(os.environ.get("CHECKIN_CLOSES_MINUTES", "30"))


# AI (OpenAI): the review summaries, "What to watch tonight?" and the sales report. The key stays on the server
# (main/ai.py). Without a key the site works the same, without these parts.
OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY", "").strip()
OPENAI_MODEL = os.environ.get("OPENAI_MODEL", "gpt-5-mini").strip()

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"plain": {"format": "{asctime} {levelname} {name}: {message}", "style": "{"}},
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "plain"},
        # payments.log: every payment check, webhook, refund and email attempt (no card numbers, no keys)
        "payments_file": {"class": "logging.handlers.RotatingFileHandler", "filename": BASE_DIR / "payments.log",
                          "maxBytes": 2_000_000, "backupCount": 5, "formatter": "plain", "encoding": "utf-8"},
    },
    "loggers": {
        "bookings": {"handlers": ["console"], "level": "INFO"},
        "bookings.payments": {"handlers": ["console", "payments_file"], "level": "INFO", "propagate": False},
        "main.ai": {"handlers": ["console"], "level": "WARNING"},
    },
}

# The YouTube trailer in the 3D hall needs to know which site it is playing on (Django's default is "same-origin")
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"
