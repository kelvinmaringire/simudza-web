"""
Django settings for the simudza project.

Single settings module. Anything that differs between machines or between
development and production is read from the environment (loaded from .env by
python-dotenv), so this file is the only settings file the project needs.

https://docs.djangoproject.com/en/6.1/ref/settings/
"""

import os
from pathlib import Path

from dotenv import load_dotenv

PROJECT_DIR = Path(__file__).resolve().parent
BASE_DIR = PROJECT_DIR.parent

load_dotenv(BASE_DIR / ".env")


def env_str(name, default=""):
    # A variable that is present but blank (e.g. `DJANGO_ALLOWED_HOSTS=` in .env)
    # counts as unset, otherwise it silently overrides the default with "".
    value = os.getenv(name, "").strip()
    return value or default


def env_bool(name, default=False):
    return env_str(name, str(default)).lower() in {"1", "true", "yes", "on"}


def env_list(name, default=""):
    return [item.strip() for item in env_str(name, default).split(",") if item.strip()]


DJANGO_ENV = env_str("DJANGO_ENV", "development")

# SECURITY WARNING: keep the secret key used in production secret!
SECRET_KEY = env_str(
    "DJANGO_SECRET_KEY",
    "django-insecure-aa@9b%_$=tnom%z_vnkrkd0to8il7l+g*jy1=35e+wzh&*oxl#",
)

# SECURITY WARNING: don't run with debug turned on in production!
DEBUG = env_bool("DJANGO_DEBUG", DJANGO_ENV != "production")

ALLOWED_HOSTS = env_list(
    "DJANGO_ALLOWED_HOSTS",
    # In development accept any Host so container IPs / LAN addresses work too.
    "*" if DEBUG else "simudza.com,localhost,127.0.0.1,[::1]",
)

# One rule for "a real host this site is reached on", used both to trust CSRF
# origins and to work out the site's own base URL below.
_PRIVATE_HOST_PREFIXES = ("localhost", "127.", "[", "*")
_public_hosts = [
    host for host in ALLOWED_HOSTS if not host.startswith(_PRIVATE_HOST_PREFIXES)
]

CSRF_TRUSTED_ORIGINS = [f"https://{host}" for host in _public_hosts]


# Application definition

INSTALLED_APPS = [
    "home",
    "search",
    "accounts",
    "businesses",
    "categories",
    "products",
    "directory",
    "inventory",
    "marketplace",
    "reviews",
    "history",
    "duplicates",
    "seo",

    "wagtail.contrib.forms",
    "wagtail.contrib.redirects",
    "wagtail.contrib.settings",
    "wagtail.embeds",
    "wagtail.sites",
    "accounts.apps.SimudzaUsersAppConfig",
    "wagtail.snippets",
    "wagtail.documents",
    "wagtail.images",
    "wagtail.search",
    "wagtail.admin",
    "wagtail",
    "modelcluster",
    "taggit",
    "django_filters",
    "import_export",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # Installed for its bundled sitemap.xml / sitemap_index.xml templates; the
    # Sitemap classes live in seo/sitemaps.py. It needs no database table and
    # works without django.contrib.sites, which this project does not use.
    "django.contrib.sitemaps",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "history.middleware.HistoryMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "wagtail.contrib.redirects.middleware.RedirectMiddleware",
]

ROOT_URLCONF = "simudza.urls"

# Cached in development too: uncached, each page re-opens thousands of template
# paths, which takes seconds on a Docker bind mount. runserver's autoreloader
# clears this cache when a template changes; `uvicorn --reload` would not.
_TEMPLATE_LOADERS = [
    (
        "django.template.loaders.cached.Loader",
        [
            "django.template.loaders.filesystem.Loader",
            "django.template.loaders.app_directories.Loader",
        ],
    )
]

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [
            PROJECT_DIR / "templates",
        ],
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "marketplace.context_processors.cart_context",
                "simudza.utils.context_processors.static_version",
                "simudza.utils.context_processors.verification_visibility",
                "seo.context_processors.page_meta",
            ],
            "loaders": _TEMPLATE_LOADERS,
        },
    },
]

WSGI_APPLICATION = "simudza.wsgi.application"
ASGI_APPLICATION = "simudza.asgi.application"


# Database
# https://docs.djangoproject.com/en/6.1/ref/settings/#databases
# PostgreSQL when POSTGRES_DB is set (the docker compose setup), SQLite otherwise.

if os.getenv("POSTGRES_DB"):
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": os.getenv("POSTGRES_DB"),
            "USER": os.getenv("POSTGRES_USER", "postgres"),
            "PASSWORD": os.getenv("POSTGRES_PASSWORD", ""),
            "HOST": os.getenv("POSTGRES_HOST", "localhost"),
            "PORT": os.getenv("POSTGRES_PORT", "5432"),
            "CONN_MAX_AGE": 60,
        }
    }
    # Wagtail's database search backend uses SearchVectorField/GinIndex on
    # PostgreSQL, both of which require this app.
    INSTALLED_APPS.append("django.contrib.postgres")
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }


# Custom user model. Must stay set before the first migration is applied.
AUTH_USER_MODEL = "accounts.CustomUser"

LOGIN_URL = "accounts:login"
LOGIN_REDIRECT_URL = "accounts:dashboard"
LOGOUT_REDIRECT_URL = "accounts:login"


# Password validation
# https://docs.djangoproject.com/en/6.1/ref/settings/#auth-password-validators

AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.CommonPasswordValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.NumericPasswordValidator",
    },
]


# Internationalization
# https://docs.djangoproject.com/en/6.1/topics/i18n/

LANGUAGE_CODE = "en-us"

TIME_ZONE = os.getenv("TIME_ZONE", "UTC")

USE_I18N = True

USE_TZ = True


# Static files (CSS, JavaScript, Images)
# https://docs.djangoproject.com/en/6.1/howto/static-files/

STATICFILES_FINDERS = [
    "django.contrib.staticfiles.finders.FileSystemFinder",
    "django.contrib.staticfiles.finders.AppDirectoriesFinder",
]

STATICFILES_DIRS = [
    PROJECT_DIR / "static",
]

STATIC_ROOT = BASE_DIR / "static"
STATIC_URL = "/static/"

MEDIA_ROOT = BASE_DIR / "media"
MEDIA_URL = "/media/"

# Default storage settings
# See https://docs.djangoproject.com/en/6.1/ref/settings/#std-setting-STORAGES
STORAGES = {
    "default": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
    },
    "staticfiles": {
        "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage",
    },
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Django sets a maximum of 1000 fields per form by default, but particularly complex page models
# can exceed this limit within Wagtail's page editor.
DATA_UPLOAD_MAX_NUMBER_FIELDS = 10_000


# Email

EMAIL_BACKEND = os.getenv(
    "EMAIL_BACKEND",
    "django.core.mail.backends.smtp.EmailBackend"
    if DJANGO_ENV == "production"
    else "django.core.mail.backends.console.EmailBackend",
)
EMAIL_HOST = os.getenv("EMAIL_HOST", "localhost")
EMAIL_PORT = int(os.getenv("EMAIL_PORT", "25"))
EMAIL_USE_TLS = env_bool("EMAIL_USE_TLS")
EMAIL_HOST_USER = os.getenv("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = os.getenv("EMAIL_HOST_PASSWORD", "")
DEFAULT_FROM_EMAIL = os.getenv("DEFAULT_FROM_EMAIL", "webmaster@localhost")


# Security settings that only make sense behind the production TLS proxy.

if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True


# Wagtail settings

# Fallback name for the Wagtail admin and for any surface asking what this site
# is called. The Site row's own site_name wins where one is set; keep the two in
# step with `manage.py set_default_site`.
WAGTAIL_SITE_NAME = "Simudza"

# Search
# https://docs.wagtail.org/en/stable/topics/search/backends.html
WAGTAILSEARCH_BACKENDS = {
    "default": {
        "BACKEND": "wagtail.search.backends.database",
    }
}

# The site's own base URL, used for full URLs outside a request: Wagtail admin
# notification emails, and the hostname `manage.py set_default_site` writes to
# the Wagtail Site row. No '/admin', no trailing slash.
#
# Defaults to the first real host in ALLOWED_HOSTS so a production deploy is
# right without anyone remembering to set it. In development it cannot be
# guessed — the container listens on 8000 but the port published to the browser
# is whatever docker-compose maps it to — so set it in .env there.
WAGTAILADMIN_BASE_URL = env_str(
    "WAGTAILADMIN_BASE_URL",
    f"https://{_public_hosts[0]}" if _public_hosts and not DEBUG
    else "http://localhost:8000",
)

# Wagtail image collection for logos uploaded from the owner dashboard. Looked up
# by name (ids differ between environments) and created under Root if missing.
BUSINESS_LOGO_COLLECTION_NAME = "Businesses"

# Allowed file extensions for documents in the document library.
# This can be omitted to allow all files, but note that this may present a security risk
# if untrusted users are allowed to upload files -
# see https://docs.wagtail.org/en/stable/advanced_topics/deploying.html#user-uploaded-files
WAGTAILDOCS_EXTENSIONS = ['csv', 'docx', 'key', 'odt', 'pdf', 'pptx', 'rtf', 'txt', 'xlsx', 'zip']

# Maximum upload size for documents in bytes.
WAGTAILDOCS_MAX_UPLOAD_SIZE = 10 * 1024 * 1024  # 10MB

PAYSTACK_PUBLIC_KEY = env_str("paystack_public_key")
PAYSTACK_SECRET_KEY = env_str("paystack_secret_key")
# Fallback when Wagtail MarketplaceSettings has not been configured yet.
# Prefer Settings → Marketplace in Wagtail admin (ZAR or USD).
PAYSTACK_CURRENCY = env_str("PAYSTACK_CURRENCY", "ZAR")
MARKETPLACE_DELIVERY_FEE = env_str("MARKETPLACE_DELIVERY_FEE", "5.00")

IMPORT_EXPORT_TMP_STORAGE_CLASS = "import_export.tmp_storages.MediaStorage"
IMPORT_EXPORT_IMPORT_PERMISSION_CODE = "add"
IMPORT_EXPORT_EXPORT_PERMISSION_CODE = "view"
