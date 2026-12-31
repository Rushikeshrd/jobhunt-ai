import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BASE_DIR.parent
load_dotenv(PROJECT_ROOT / ".env")


def env_required(name):
    value = os.environ.get(name, "").strip()
    if not value:
        raise ImproperlyConfigured(f"{name} is not set. Copy .env.example to .env and fill it in.")
    return value


def env_bool(name, default=False):
    value = os.environ.get(name)
    return default if value is None else value.strip().lower() in {"1", "true", "yes", "on"}


def env_list(name, default=""):
    return [item.strip() for item in os.environ.get(name, default).split(",") if item.strip()]


SECRET_KEY = env_required("DJANGO_SECRET_KEY")
DEBUG = env_bool("DJANGO_DEBUG")
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1")
TRUSTED_ORIGINS = env_list("TRUSTED_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
LOCAL_SINGLE_USER_MODE = env_bool("LOCAL_SINGLE_USER_MODE")
RELEVANT_MATCH_THRESHOLD = int(os.environ.get("RELEVANT_MATCH_THRESHOLD", "60"))

# Which provider in integrations/ai writes suggestions. Without a key, AI features are off.
AI_PROVIDER = os.environ.get("AI_PROVIDER") or "groq"
AI_PROVIDERS = {
    "groq": {
        "api_key": os.environ.get("GROQ_API_KEY", "").strip(),
        "model": os.environ.get("GROQ_MODEL") or "openai/gpt-oss-120b",
    },
}

# Contact discovery. Providers without a key are skipped; with none, only contacts the user adds are available.
CONTACT_PROVIDERS = {
    "hunter": {"api_key": os.environ.get("HUNTER_API_KEY", "").strip()},
    "apollo": {"api_key": os.environ.get("APOLLO_API_KEY", "").strip()},
    "skrapp": {"api_key": os.environ.get("SKRAPP_API_KEY", "").strip()},
}
CONTACT_PROVIDER_ORDER = env_list("CONTACT_PROVIDER_ORDER") or list(CONTACT_PROVIDERS)

# Sending through Gmail. Without a client ID and secret, emails can be drafted but not sent.
GOOGLE_OAUTH = {
    "client_id": os.environ.get("GOOGLE_CLIENT_ID", "").strip(),
    "client_secret": os.environ.get("GOOGLE_CLIENT_SECRET", "").strip(),
    "redirect_uri": os.environ.get("GOOGLE_REDIRECT_URI") or "http://127.0.0.1:5173/api/gmail/callback/",
}
OUTREACH_DAILY_LIMIT = int(os.environ.get("OUTREACH_DAILY_LIMIT") or "20")

INSTALLED_APPS = [
    "django.contrib.contenttypes",
    "django.contrib.auth",
    "rest_framework",
    "apps.common",
    "apps.profiles",
    "apps.resumes",
    "apps.jobs",
    "apps.matching",
    "apps.contacts",
    "apps.applications",
    "apps.outreach",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
AUTH_USER_MODEL = "profiles.User"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": env_required("POSTGRES_DB"),
        "USER": env_required("POSTGRES_USER"),
        "PASSWORD": env_required("POSTGRES_PASSWORD"),
        "HOST": os.environ.get("POSTGRES_HOST", "127.0.0.1"),
        "PORT": os.environ.get("POSTGRES_PORT", "5432"),
        "OPTIONS": {"connect_timeout": 5},
    }
}

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["apps.profiles.authentication.LocalUserAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
    "EXCEPTION_HANDLER": "apps.common.exceptions.api_exception_handler",
}

LANGUAGE_CODE = "en-us"
TIME_ZONE = os.environ.get("DJANGO_TIME_ZONE", "UTC")
USE_I18N = False
USE_TZ = True

# Private storage: there is deliberately no MEDIA_URL and no route serving these files.
MEDIA_ROOT = Path(os.environ.get("MEDIA_ROOT") or PROJECT_ROOT / "media")
RESUME_MAX_UPLOAD_BYTES = int(os.environ.get("RESUME_MAX_UPLOAD_MB", "5")) * 1024 * 1024

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"standard": {"format": "{asctime} {levelname} {name}: {message}", "style": "{"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "standard"}},
    "root": {"handlers": ["console"], "level": os.environ.get("LOG_LEVEL", "INFO")},
}
