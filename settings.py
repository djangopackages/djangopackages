# Django settings
import sys
from pathlib import Path

import environ
import sentry_sdk
import structlog
from django.template.defaultfilters import slugify
from sentry_sdk.integrations.django import DjangoIntegration
from sentry_sdk.integrations.redis import RedisIntegration

from core import __version__

env = environ.Env()

BASE_DIR = Path(__file__).parent

PROJECT_ROOT = Path(__file__).parent

DEBUG = env.bool("DJANGO_DEBUG", True)
TEMPLATE_DEBUG = env.bool("TEMPLATE_DEBUG", True)
TEST_MODE = "pytest" in sys.modules or "test" in sys.argv

########## CACHE
# Production sets CACHE_URL to Redis; without it, each process has its own cache.
CACHES = {"default": env.cache_url("CACHE_URL", default="locmemcache://")}

REDIS_URL = env("CACHE_URL", default=None)


INTERNAL_IPS = [
    "127.0.0.1",
]

ADMINS = [
    ("Django Packages", "info@djangopackages.org"),
]

MANAGERS = ADMINS

# Local time zone for this installation. Choices can be found here:
# http://en.wikipedia.org/wiki/List_of_tz_zones_by_name
# although not all choices may be available on all operating systems.
# If running in a Windows environment this must be set to the same as your
# system time zone.
TIME_ZONE = "America/New_York"

# Language code for this installation. All choices can be found here:
# http://www.i18nguy.com/unicode/language-identifiers.html
LANGUAGE_CODE = "en-us"

SITE_ID = 1

# If you set this to False, Django will make some optimizations so as not
# to load the internationalization machinery.
USE_I18N = True

USE_TZ = True

# Absolute path to the directory that holds media.
# Example: "/home/media/media.lawrence.com/"
MEDIA_ROOT = PROJECT_ROOT / "media" if DEBUG else Path("/data/media")

# URL that handles the media served from MEDIA_ROOT. Make sure to use a
# trailing slash if there is a path component (optional in other cases).
# Examples: "http://media.lawrence.com", "http://example.com/media/"
MEDIA_URL = "/media/"

# Absolute path to the directory that holds static files like app media.
# Example: "/home/media/media.lawrence.com/apps/"
STATIC_ROOT = PROJECT_ROOT / "collected_static"

# URL that handles the static files like app media.
# Example: "http://media.lawrence.com"
STATIC_URL = "/static/"

# Additional directories which hold static files
STATICFILES_DIRS = [
    PROJECT_ROOT.joinpath("static"),
]

# WhiteNoise static file storage configuration
# This enables compression and proper serving of static files in production
# Using CompressedStaticFilesStorage instead of CompressedManifestStaticFilesStorage
# to avoid post-processing failures with third-party CSS files (e.g., phosphor-icons)
if not DEBUG:
    STORAGES = {
        "default": {
            "BACKEND": "django.core.files.storage.FileSystemStorage",
        },
        "staticfiles": {
            "BACKEND": "whitenoise.storage.CompressedStaticFilesStorage",
        },
    }

HEALTHCHECK = env.bool("HEALTHCHECK", False)
PACKAGE_HEALTHCHECK_URL = env.str("PACKAGE_HEALTHCHECK_URL", "")
PYPI_HEALTHCHECK_URL = env.str("PYPI_HEALTHCHECK_URL", "")
SEARCHV3_HEALTHCHECK_URL = env.str("SEARCHV3_HEALTHCHECK_URL", "")

# Configure Redis
REDIS_HOST = env("REDIS_HOST", default="redis")


# Use the default admin media prefix, which is...
# ADMIN_MEDIA_PREFIX = "/static/admin/"


MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "django_htmx.middleware.HtmxMiddleware",
    "waffle.middleware.WaffleMiddleware",
    "django_structlog.middlewares.RequestMiddleware",
    "maintenance_mode.middleware.MaintenanceModeMiddleware",
    # Last, so it only answers 404s with a Redirect row from the admin.
    "django.contrib.redirects.middleware.RedirectFallbackMiddleware",
]

TEMPLATES = [
    {
        "APP_DIRS": True,
        # See: https://docs.djangoproject.com/en/dev/ref/settings/#std:setting-TEMPLATES-BACKEND
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        # See: https://docs.djangoproject.com/en/dev/ref/settings/#template-dirs
        "DIRS": [
            PROJECT_ROOT.joinpath("templates"),
        ],
        "OPTIONS": {
            # See: https://docs.djangoproject.com/en/dev/ref/settings/#template-debug
            "debug": TEMPLATE_DEBUG,
            # See: https://docs.djangoproject.com/en/dev/ref/settings/#template-loaders
            # See: https://docs.djangoproject.com/en/dev/ref/settings/#template-context-processors
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.template.context_processors.i18n",
                "django.template.context_processors.media",
                "django.template.context_processors.static",
                "django.template.context_processors.tz",
                "django.contrib.messages.context_processors.messages",
                # Your stuff: custom template context processors go here
                "maintenance_mode.context_processors.maintenance_mode",
                "package.context_processors.used_packages_list",
                "profiles.context_processors.lazy_profile",
                "social_django.context_processors.backends",
                "social_django.context_processors.login_redirect",
                "core.context_processors.core_values",
                "banners.context_processors.active_banner",
            ],
        },
    },
]

AUTHENTICATION_BACKENDS = [
    "django.contrib.auth.backends.ModelBackend",
]

PROJECT_APPS = [
    "banners",
    "grid",
    "apiv3",
    "blog",
    "classifiers",
    "core",
    "favorites",
    # "commands",
    "feeds",
    "homepage",
    "package",
    "probes",
    "products",
    "profiles",
    "searchv3",
]

PREREQ_APPS = [
    # Django
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.postgres",
    "django.contrib.redirects",
    "django.contrib.sessions",
    "django.contrib.sitemaps",
    "django.contrib.sites",
    "django.contrib.messages",
    "django.contrib.humanize",
    "django.contrib.staticfiles",
    # external
    "maintenance_mode",
    "django_better_admin_arrayfield",
    "django_extensions",
    "django_htmx",
    "django_tailwind_cli",
    "rest_framework",
    "reversion",
    "social_django",
    "waffle",
    "django_q",
    "django_prodserver",
    # health checks
    "health_check",
]

INSTALLED_APPS = PREREQ_APPS + PROJECT_APPS

# Set the default scheme for forms.URLField to "https"
# TODO: Remove transitional setting in Django 6.0
FORMS_URLFIELD_ASSUME_HTTPS = True

MESSAGE_STORAGE = "django.contrib.messages.storage.session.SessionStorage"

ABSOLUTE_URL_OVERRIDES = {
    "auth.user": lambda o: "/profiles/%s/" % o.username,
}

AUTH_PROFILE_MODULE = "profiles.Profile"

LOGIN_URL = "/login/"
LOGIN_REDIRECT_URLNAME = "home"
LOGOUT_REDIRECT_URL = "/"

EMAIL_CONFIRMATION_DAYS = 2
EMAIL_DEBUG = DEBUG

CACHE_TIMEOUT = 60 * 60

ROOT_URLCONF = "urls"

SECRET_KEY = env("SECRET_KEY", default="CHANGEME")

DEFAULT_FROM_EMAIL = "Django Packages <djangopackages-noreply@djangopackages.org>"

# Nothing in the site sends mail today, so this is deliberately the plain
# SMTP backend with no host configured: a stray send fails loudly instead of
# quietly going nowhere. It is read from the environment so wiring up a real
# provider is a config change rather than a deploy.
EMAIL_BACKEND = env(
    "EMAIL_BACKEND", default="django.core.mail.backends.smtp.EmailBackend"
)
EMAIL_SUBJECT_PREFIX = env("EMAIL_SUBJECT_PREFIX", default="[Django Packages] ")

SERVER_EMAIL = "info@djangopackages.org"

PACKAGINATOR_HELP_TEXT = {
    "REPO_URL": "Enter your project repo hosting URL here. Example: https://github.com/djangopackages/djangopackages",
    "PYPI_URL": "<strong>Leave this blank if this package does not have a PyPI release.</strong> What PyPI uses to index your package. Example: django-uni-form",
}

PACKAGINATOR_SEARCH_PREFIX = "django"

# if set to False any auth user can add/modify packages
# only django admins can delete
RESTRICT_PACKAGE_EDITORS = False

# if set to False  any auth user can add/modify grids
# only django admins can delete
if DEBUG:
    RESTRICT_GRID_EDITORS = True
else:
    RESTRICT_GRID_EDITORS = False

# New accounts can't edit grids, and the grids they create wait for review,
# until both the Django Packages and GitHub accounts are at least this old
NEW_ACCOUNT_REVIEW_DAYS = env.int("NEW_ACCOUNT_REVIEW_DAYS", default=7)
NEW_GITHUB_ACCOUNT_REVIEW_DAYS = env.int("NEW_GITHUB_ACCOUNT_REVIEW_DAYS", default=90)

# Sentry Configuration

if SENTRY_DSN := env("DJANGO_SENTRY_DSN", default=None):
    sentry_sdk.init(
        dsn=SENTRY_DSN,
        integrations=[DjangoIntegration(), RedisIntegration()],
        release=f"{__version__}",
        traces_sample_rate=env.float("SENTRY_TRACES_SAMPLE_RATE", default=0.025),
        # sentry-sdk 3 replaced profiles_sample_rate; "trace" lifecycle profiles sampled transactions like before
        profile_session_sample_rate=env.float(
            "SENTRY_PROFILES_SAMPLE_RATE", default=0.1
        ),
        profile_lifecycle="trace",
        # sentry-sdk 3 dropped send_default_pii; user info is collected by default via data_collection
    )


LOCAL_INSTALLED_APPS = []

########################## Site specific stuff
FRAMEWORK_TITLE = env("FRAMEWORK_TITLE", default="Django")
SITE_TITLE = env("SITE_TITLE", default="Django Packages")

# Where git checkouts of the packages we index are kept. Mounted from the
# host in compose, so the clones outlive a container and can be inspected
# or deleted without Docker.
PACKAGE_REPO_ROOT = Path(env("PACKAGE_REPO_ROOT", default="/data/repos"))

# Package discovery on BigQuery (`pypi_discover`, #1810). The whole
# service-account JSON, as one env var. Empty means the command refuses
# to run; nothing else on the site touches Google.
GOOGLE_BIGQUERY_CREDENTIALS = env("GOOGLE_BIGQUERY_CREDENTIALS", default="")
# Per-query cap so a bad query fails rather than bills. 20 GB is several
# times what the classifier search needs and a tiny fraction of the free tier.
GOOGLE_BIGQUERY_MAX_BYTES_BILLED = env.int(
    "GOOGLE_BIGQUERY_MAX_BYTES_BILLED", default=20 * 1024**3
)
# Email sent as the From header to packages.ecosyste.ms so our requests
# land in their polite pool. Optional; empty means the common pool.
ECOSYSTEMS_CONTACT_EMAIL = env("ECOSYSTEMS_CONTACT_EMAIL", default="")

# Bump this to force every social card to be re-rendered.
#
# The screenshot service caches by the URL it is asked to fetch and nothing
# else, so this rides along on that URL as a query string. Without it a bad
# render sticks around: when the card routes were first deployed, the
# renderer had already cached our 404 page against several of them.
OG_IMAGE_VERSION = env("OG_IMAGE_VERSION", default="2")

# The lowest score a package needs to appear in a grid's comparison table.
# Packages below it still count toward the grid's total and still appear
# on the grid's full package list; they are only left out of the
# side-by-side. A grid where nothing clears the bar falls back to showing
# whatever scores above zero (see grid/scoring.py). Raise or lower it per
# environment without a deploy.
#
# The score is 0 to 100: seven checks at 20 points each, scaled, then faded
# by time since the last release (searchv3/rules.py). `manage.py compare_scores --new-min N` shows what
# another value would do to the grids before it is changed.
PACKAGE_SCORE_MIN = env.int("PACKAGE_SCORE_MIN", default=48)

if LOCAL_INSTALLED_APPS:
    INSTALLED_APPS.extend(LOCAL_INSTALLED_APPS)

SUPPORTED_REPO = ["bitbucket", "github", "gitlab", "codeberg", "forgejo"]

AUTHENTICATION_BACKENDS = (
    "social_core.backends.github.GithubOAuth2",
    "django.contrib.auth.backends.ModelBackend",
)

# TypeSafe settings, for the Jev-backed review commands in grid/ai.py.
# Empty by default so the app starts without it. The commands that need it
# say so when they are run.
TYPESAFE_API_KEY = env("TYPESAFE_API_KEY", default="")

# GitLab settings
GITLAB_TOKEN = env("GITLAB_TOKEN", default="")

# GitHub settings
GITHUB_API_SECRET = env("GITHUB_API_SECRET", default="")
GITHUB_APP_ID = env("GITHUB_APP_ID", default="")
GITHUB_TOKEN = env("GITHUB_TOKEN", default="")

# GitHub OAuth for login settings
SOCIAL_AUTH_ASSOCIATE_URL_NAME = "associate_complete"
SOCIAL_AUTH_COMPLETE_URL_NAME = "socialauth_complete"
SOCIAL_AUTH_ENABLED_BACKENDS = ("github",)
SOCIAL_AUTH_GITHUB_KEY = env("SOCIAL_AUTH_GITHUB_KEY", default=GITHUB_APP_ID)
SOCIAL_AUTH_GITHUB_SECRET = env("SOCIAL_AUTH_GITHUB_SECRET", default=GITHUB_API_SECRET)


def SOCIAL_AUTH_DEFAULT_USERNAME(u):
    return slugify(u)


SOCIAL_AUTH_GITHUB_EXTRA_DATA = ["created_at"]
SOCIAL_AUTH_CHANGE_SIGNAL_ONLY = True
SOCIAL_AUTH_REDIRECT_IS_HTTPS = True
SOCIAL_AUTH_ADMIN_USER_SEARCH_FIELDS = ["username", "first_name", "email"]
LOGIN_REDIRECT_URL = "/"

# associate user via email
# SOCIAL_AUTH_ASSOCIATE_BY_MAIL = True


########## DATABASE CONFIGURATION
# ------------------------------------------------------------------------------
# Raises ImproperlyConfigured exception if DATABASE_URL not in os.environ
DATABASES = {"default": env.db("DATABASE_URL")}
DATABASES["default"]["CONN_HEALTH_CHECKS"] = True

# Connection pooling with psycopg3
# Requires CONN_MAX_AGE=0 when enabled
if ENABLE_CONN_POOL := env.bool("ENABLE_CONN_POOL", default=False):
    DATABASES["default"]["CONN_MAX_AGE"] = 0
    DATABASES["default"]["OPTIONS"] = {
        "pool": {
            "min_size": 4,
            "max_size": 16,
            "timeout": 10,
            "max_lifetime": 1800,
            "max_idle": 300,
        }
    }

########## END DATABASE CONFIGURATION


DEFAULT_AUTO_FIELD = "django.db.models.AutoField"

WSGI_APPLICATION = "wsgi.application"

if DEBUG and not TEST_MODE:
    INSTALLED_APPS += ["debug_toolbar"]
    MIDDLEWARE.append("debug_toolbar.middleware.DebugToolbarMiddleware")
    DEBUG_TOOLBAR_CONFIG = {
        "INTERCEPT_REDIRECTS": False,
        "SHOW_TOOLBAR_CALLBACK": lambda _request: DEBUG,
    }

########## django-secure

# TODO: remove django-secure
if not DEBUG:
    INSTALLED_APPS += [
        "djangosecure",
    ]

    # set this to 60 seconds and then to 518400 when you can prove it works
    SECURE_HSTS_SECONDS = 60
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_FRAME_DENY = True
    SECURE_CONTENT_TYPE_NOSNIFF = True
    SECURE_BROWSER_XSS_FILTER = True
    SESSION_COOKIE_SECURE = True
    SESSION_COOKIE_HTTPONLY = True

    # TODO: Change this to True when we get closer to real deployment
    SECURE_SSL_REDIRECT = False
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

    ########## end django-secure


ADMIN_URL_BASE = env("ADMIN_URL_BASE", default="admin/")

if not DEBUG:
    LOGGING = {
        "version": 1,
        "disable_existing_loggers": True,
        "root": {
            "level": "WARNING",
            "handlers": ["console"],
        },
        "formatters": {
            "json_formatter": {
                "()": structlog.stdlib.ProcessorFormatter,
                "processor": structlog.processors.JSONRenderer(),
            },
            "plain_console": {
                "()": structlog.stdlib.ProcessorFormatter,
                "processor": structlog.dev.ConsoleRenderer(),
            },
            "key_value": {
                "()": structlog.stdlib.ProcessorFormatter,
                "processor": structlog.processors.KeyValueRenderer(
                    key_order=["timestamp", "level", "event", "logger"]
                ),
            },
            "verbose": {
                "format": "%(levelname)s %(asctime)s %(module)s "
                "%(process)d %(thread)d %(message)s"
            },
        },
        "handlers": {
            "console": {
                "level": "DEBUG",
                "class": "logging.StreamHandler",
                "formatter": "plain_console",
            },
        },
        "loggers": {
            "django.db.backends": {
                "level": "ERROR",
                "handlers": ["console"],
                "propagate": True,
            },
            "django_structlog": {
                "handlers": ["console"],
                "level": "INFO",
                "propagate": False,
            },
        },
    }

    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.stdlib.filter_by_level,
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.stdlib.add_logger_name,
            structlog.stdlib.add_log_level,
            structlog.stdlib.PositionalArgumentsFormatter(),
            structlog.processors.StackInfoRenderer(),
            structlog.processors.format_exc_info,
            structlog.processors.UnicodeDecoder(),
            structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
        ],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )


URL_REGEX_GITHUB = r"(?:http|https|git)://github.com/[^/]*/([^/]*)/{0,1}"

########### redis setup

# import redis
# from rq import Worker, Queue, Connection

########### end redis setup

########### SEKURITY
ALLOWED_HOSTS = ["*"]

REST_FRAMEWORK = {
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.LimitOffsetPagination",
    "PAGE_SIZE": 20,
}

WAFFLE_CREATE_MISSING_SWITCHES = True
WAFFLE_CREATE_MISSING_FLAGS = True

# django-maintenance-mode settings
MAINTENANCE_MODE = None

# alternatively it is possible to use the default storage backend
MAINTENANCE_MODE_STATE_BACKEND = "maintenance_mode.backends.DefaultStorageBackend"

# if True admin site will not be affected by the maintenance-mode page
MAINTENANCE_MODE_IGNORE_ADMIN_SITE = True

# django-prodserver settings
# https://django-prodserver.readthedocs.io
PRODUCTION_PROCESSES = {
    "web": {
        "BACKEND": "django_prodserver.backends.servers.gunicorn.GunicornServer",
        "ARGS": {
            "bind": "0.0.0.0:8000",
            "workers": "6",
            "threads": "4",
        },
    },
    "worker": {
        "BACKEND": "django_prodserver.backends.workers.django_q2.DjangoQ2Worker",
        "ARGS": {},
    },
    # Local development: one worker with gunicorn's reloader.
    "dev": {
        "BACKEND": "django_prodserver.backends.servers.gunicorn.GunicornServer",
        "ARGS": {
            "bind": "0.0.0.0:8000",
            "workers": "1",
            "reload": None,
        },
    },
}

# django-q2 settings
# https://django-q2.readthedocs.io/en/stable/configure.html
Q_CLUSTER = {
    "name": "djangopackages",
    "timeout": 600,  # this won't work for longer running tasks that might take hours to run
    "retry": 700,
    "max_attempts": 1,
    "workers": 4,
}

if Q_REDIS_URL := env("Q_REDIS_URL", default=None):
    Q_CLUSTER["redis"] = Q_REDIS_URL
else:
    Q_CLUSTER["orm"] = "default"

if DEBUG:
    DOCS_URL = "http://0.0.0.0:4000"
else:
    DOCS_URL = "https://docs.djangopackages.org/en/latest"

TAILWIND_CLI_AUTOMATIC_DOWNLOAD = DEBUG
TAILWIND_CLI_DIST_CSS = "css/tailwind.css"
TAILWIND_CLI_SRC_CSS = "tailwindcss.css"
TAILWIND_CLI_VERSION = "4.1.14"

# searchv3 — PostgreSQL full-text search settings
# PostgreSQL text search configuration (dictionary/stemming language).
SEARCHV3_SEARCH_CONFIG = "english"
# When enabled, adds a small weight boost to ranking.
SEARCHV3_USE_WEIGHT_BOOST = True
# Size of that ranking boost (higher value = stronger influence).
SEARCHV3_WEIGHT_BOOST = 0.02
# Enables typo-tolerant matching via trigram similarity.
SEARCHV3_USE_FUZZY = True
# Minimum trigram similarity required for fuzzy matches (0 to 1).
SEARCHV3_TRIGRAM_THRESHOLD = 0.2

DISPLAY_GRID_FEATURES = env.bool("DISPLAY_GRID_FEATURES", default=True)
