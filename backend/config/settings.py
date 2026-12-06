"""Django settings for MojeNajemne.cz.

Configuration comes from environment variables. Defaults are for local development only.
"""

import os
from pathlib import Path

import dj_database_url
from celery.schedules import crontab

BASE_DIR = Path(__file__).resolve().parent.parent


def env_bool(name: str, default: bool = False) -> bool:
    return os.environ.get(name, str(default)).lower() in {"1", "true", "yes", "on"}


DEBUG = env_bool("DJANGO_DEBUG", False)
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "")
if not SECRET_KEY:
    if not DEBUG:
        raise RuntimeError("DJANGO_SECRET_KEY must be set when DJANGO_DEBUG is off")
    SECRET_KEY = "dev-only-insecure-key"

ALLOWED_HOSTS = [
    h for h in os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",") if h
]
CSRF_TRUSTED_ORIGINS = [
    o
    for o in os.environ.get("DJANGO_CSRF_TRUSTED_ORIGINS", "http://localhost:5173").split(",")
    if o
]

INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.postgres",
    "rest_framework",
    "allauth",
    "allauth.account",
    "allauth.socialaccount",
    "allauth.socialaccount.providers.google",
    "organizations",
    "leasing",
    "ledger",
    "signing",
    "portal",
    "banking",
    "mailing",
    "notifications",
    "administration",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "allauth.account.middleware.AccountMiddleware",
]

ROOT_URLCONF = "config.urls"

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
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

DATABASES = {
    "default": dj_database_url.config(
        default="postgres://mojenajemne:mojenajemne@localhost:5432/mojenajemne",
        # runserver opens a thread (and so a connection) per request; the e2e stack sets 0 so
        # parallel tests do not use up PostgreSQL's connection slots.
        conn_max_age=int(os.environ.get("DJANGO_CONN_MAX_AGE", "60")),
    )
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "cs"
TIME_ZONE = "Europe/Prague"
USE_I18N = True
USE_TZ = True

# Uploaded files (unit photos) are private: no MEDIA_URL, the API serves them after a
# permission check. In production point MEDIA_ROOT at persistent, backed-up storage.
MEDIA_ROOT = Path(os.environ.get("MEDIA_ROOT", BASE_DIR / "media"))
# Production keeps uploads in a private, versioned S3 bucket (infra/terraform/files.tf): each file
# is durable as soon as it is uploaded. Downloads still go through the API's permission checks
# (the app streams the file), so the bucket is never readable from outside.
FILES_S3_BUCKET = os.environ.get("FILES_S3_BUCKET", "")
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}
if FILES_S3_BUCKET:
    STORAGES["default"] = {
        "BACKEND": "storages.backends.s3.S3Storage",
        "OPTIONS": {
            "bucket_name": FILES_S3_BUCKET,
            "region_name": os.environ.get("FILES_S3_REGION", ""),
            "access_key": os.environ.get("FILES_S3_ACCESS_KEY_ID", ""),
            "secret_key": os.environ.get("FILES_S3_SECRET_ACCESS_KEY", ""),
            "file_overwrite": False,  # Same names get a suffix, as on disk.
            "default_acl": None,  # The bucket enforces private ownership.
            "querystring_auth": True,
            "querystring_expire": 60,
        },
    }

STATIC_URL = "static/"
STATIC_ROOT = Path(os.environ.get("STATIC_ROOT", BASE_DIR / "staticfiles"))

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG
# Production runs behind Caddy, which terminates HTTPS and sets X-Forwarded-Proto. Caddy also
# replaces X-Forwarded-For with the address it got the request from, so the last entry is the
# visitor (REMOTE_ADDR is Caddy itself). Used for the signature audit and allauth rate limits.
BEHIND_PROXY = env_bool("DJANGO_BEHIND_PROXY", False)
if BEHIND_PROXY:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
ALLAUTH_TRUSTED_PROXY_COUNT = 1 if BEHIND_PROXY else 0

AUTHENTICATION_BACKENDS = [
    "django.contrib.auth.backends.ModelBackend",
    "allauth.account.auth_backends.AuthenticationBackend",
]

# Google login (django-allauth). Access stays invite-only: Google only signs in a user who
# already exists with the same verified e-mail; nobody can sign up through it.
GOOGLE_CLIENT_ID = os.environ.get("GOOGLE_CLIENT_ID", "")
GOOGLE_CLIENT_SECRET = os.environ.get("GOOGLE_CLIENT_SECRET", "")
SOCIALACCOUNT_PROVIDERS = {
    "google": {
        "SCOPE": ["openid", "email", "profile"],
        "AUTH_PARAMS": {"prompt": "select_account"},
        "EMAIL_AUTHENTICATION": False,
        "APPS": (
            [{"client_id": GOOGLE_CLIENT_ID, "secret": GOOGLE_CLIENT_SECRET, "key": ""}]
            if GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET
            else []
        ),
    }
}
ACCOUNT_ADAPTER = "organizations.auth_adapters.AccountAdapter"
SOCIALACCOUNT_ADAPTER = "organizations.auth_adapters.SocialAccountAdapter"
ACCOUNT_EMAIL_VERIFICATION = "none"
SOCIALACCOUNT_LOGIN_ON_GET = False  # The SPA starts the flow with a POST (CSRF-protected).
SOCIALACCOUNT_STORE_TOKENS = False
LOGIN_REDIRECT_URL = "/"
LOGIN_URL = "/"

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
}
if DEBUG:
    REST_FRAMEWORK["DEFAULT_RENDERER_CLASSES"].append(
        "rest_framework.renderers.BrowsableAPIRenderer"
    )

# Development e-mails go to files in backend/.mail/ (a local catcher without extra services);
# production sets DJANGO_EMAIL_BACKEND to SMTP.
EMAIL_BACKEND = os.environ.get(
    "DJANGO_EMAIL_BACKEND",
    "django.core.mail.backends.filebased.EmailBackend"
    if DEBUG
    else "django.core.mail.backends.smtp.EmailBackend",
)
EMAIL_FILE_PATH = os.environ.get("EMAIL_FILE_PATH", str(BASE_DIR / ".mail"))
DEFAULT_FROM_EMAIL = os.environ.get("DEFAULT_FROM_EMAIL", "MojeNajemne.cz <noreply@mojenajemne.cz>")
# Public address of the app, used in links sent by e-mail (signing links).
APP_BASE_URL = os.environ.get("APP_BASE_URL", "http://localhost:5173")
# The public website (homepage, privacy policy), linked from the footer of every e-mail.
SITE_BASE_URL = os.environ.get("SITE_BASE_URL", "https://mojenajemne.cz")
# Bank notices: each organization has <token>@INBOUND_EMAIL_DOMAIN (a catch-all mailbox).
INBOUND_EMAIL_DOMAIN = os.environ.get("INBOUND_EMAIL_DOMAIN", "avize.localhost")
# Notices delivered as files (Amazon SES → S3 → this directory on the server, infra/README.md).
BANK_INBOX_DIR = os.environ.get("BANK_INBOX_DIR", "")
# Alternatively a catch-all mailbox read over IMAP (credentials only from the environment).
BANK_IMAP_HOST = os.environ.get("BANK_IMAP_HOST", "")
BANK_IMAP_PORT = int(os.environ.get("BANK_IMAP_PORT", "993"))
BANK_IMAP_SSL = env_bool("BANK_IMAP_SSL", True)
BANK_IMAP_USER = os.environ.get("BANK_IMAP_USER", "")
BANK_IMAP_PASSWORD = os.environ.get("BANK_IMAP_PASSWORD", "")
BANK_IMAP_FOLDER = os.environ.get("BANK_IMAP_FOLDER", "INBOX")
# Portal invitations and password resets: the link to set a password is valid for 7 days.
PASSWORD_RESET_TIMEOUT = 7 * 24 * 3600
EMAIL_HOST = os.environ.get("EMAIL_HOST", "localhost")
EMAIL_PORT = int(os.environ.get("EMAIL_PORT", "1025"))
# Production sends through Amazon SES SMTP (STARTTLS on 587); credentials only from the environment.
EMAIL_HOST_USER = os.environ.get("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = os.environ.get("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = env_bool("EMAIL_USE_TLS", False)
EMAIL_TIMEOUT = 30

# Celery: periodic jobs (charge generation now; bank import and reminders later).
CELERY_BROKER_URL = os.environ.get("CELERY_BROKER_URL", "redis://localhost:6379/0")
CELERY_TIMEZONE = TIME_ZONE
CELERY_TASK_ACKS_LATE = True
CELERY_WORKER_PREFETCH_MULTIPLIER = 1
CELERY_TASK_ALWAYS_EAGER = env_bool("CELERY_TASK_ALWAYS_EAGER", False)
# Administrace → Systém (#95): the deployed commit (deploy.sh puts the image tag into .env).
APP_VERSION = os.environ.get("IMAGE_TAG", "")
APP_REPOSITORY_URL = "https://github.com/pupca/mojenajemne"
CELERY_BEAT_SCHEDULE = {
    "generate-monthly-charges": {
        "task": "ledger.tasks.generate_current_month",
        # Hourly at :05 by the clock, not "24 h after beat started": beat keeps its state in /tmp,
        # so after every restart (deploy) an interval schedule started over and never ran.
        # Generation is idempotent, so the extra runs only catch up what is missing.
        "schedule": crontab(minute=5),
    },
    "send-reminders": {
        "task": "notifications.tasks.send_reminders",
        # Hourly like charges (beat restarts on deploy); idempotent, one open reminder per lease.
        "schedule": crontab(minute=15),
    },
    "fetch-bank-notices": {
        "task": "banking.tasks.fetch_notices",
        "schedule": 60,  # Does nothing until BANK_INBOX_DIR or BANK_IMAP_HOST is set.
    },
}
