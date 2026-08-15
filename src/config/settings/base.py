"""Django settings"""

from datetime import timedelta
from pathlib import Path

import dj_database_url
import environ

from config.r2 import normalize_r2_endpoint

BASE_DIR = Path(__file__).resolve().parent.parent.parent

env = environ.Env(
    DJANGO_DEBUG=(bool, False),
    DJANGO_SECRET_KEY=(str),
    DJANGO_ALLOWED_HOSTS=(list, []),
    DJANGO_ADMIN_URL=(str),
    CACHE_PREFIX=(str, ""),
    SECURE_HSTS_SECONDS=(int, 31536000),
    CMS_BASE_DOMAIN=(str, "yourcms.com"),
    TENANT_DATABASE_DIR=(str, str(BASE_DIR / "tenants")),
    DATABASE_URL=(str),
    SQLITE_TIMEOUT=(int, 20),
    CORS_ALLOWED_ORIGINS=(list, []),
    CSRF_TRUSTED_ORIGINS=(list, []),
    ADMIN_PANEL_DEPLOYMENT_MODE=(str, "vercel"),
    ADMIN_PANEL_TEMPLATE_DIR=(str, ""),
    ADMIN_PANEL_DEPLOYMENTS_DIR=(str, str(BASE_DIR / "admin_deployments")),
    ADMIN_PANEL_LOCAL_HOST=(str, "localhost"),
    ADMIN_PANEL_LOCAL_PORT_START=(int, 3000),
    ADMIN_PANEL_LOCAL_PORT_COUNT=(int, 100),
    ADMIN_PANEL_LOCAL_DEV_COMMAND=(
        str,
        "npm run dev -- --hostname 0.0.0.0 --port {port}",
    ),
    ADMIN_PANEL_INTERNAL_API_URL=(str, ""),
    ADMIN_PANEL_DEFAULT_DOMAIN=(str, "bilzing.com"),
    CLOUDFLARE_API_TOKEN=(str, ""),
    CLOUDFLARE_ZONE_ID=(str, ""),
    CLOUDFLARE_ZONE_NAME=(str, ""),
)

DEBUG = env("DJANGO_DEBUG")
SECRET_KEY = env("DJANGO_SECRET_KEY")
ALLOWED_HOSTS = env("DJANGO_ALLOWED_HOSTS")
ADMIN_URL = env("DJANGO_ADMIN_URL")

# PostgreSQL is the global control plane. Only the CMS app is routed to the
# isolated per-tenant SQLite aliases registered by apps.tenants.databases.
TENANT_DATABASE_DIR = Path(env("TENANT_DATABASE_DIR"))
SQLITE_TIMEOUT = env("SQLITE_TIMEOUT")
TENANT_DATABASE_DIR.mkdir(parents=True, exist_ok=True)
DATABASES = {
    "default": dj_database_url.parse(
        env("DATABASE_URL"), conn_max_age=60, conn_health_checks=True
    )
}
DATABASES["default"]["ATOMIC_REQUESTS"] = True
DATABASE_ROUTERS = ["apps.tenants.router.TenantDatabaseRouter"]
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Apps settings
BASE_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
]
PACKAGES = [
    "rest_framework",
    "rest_framework.authtoken",
    "rest_framework_simplejwt.token_blacklist",
    "drf_yasg",
    "corsheaders",
    "django_filters",
    "django_json_widget",
    "django_celery_beat",
    "allauth",
    "allauth.socialaccount",
    "allauth.socialaccount.providers.google",
    "allauth.account",
]
LOCAL_APPS = ["apps.base", "apps.users", "apps.tenants", "apps.cms"]
INSTALLED_APPS = BASE_APPS + PACKAGES + LOCAL_APPS

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "apps.tenants.middleware.TenantIdentificationMiddleware",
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

AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": (
            "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"
        )
    },
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]


# Internationalization
LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

# Static files (CSS, JavaScript, Images)
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "static_collected"
MEDIA_URL = "/media/"

CORS_ALLOWED_ORIGINS = env("CORS_ALLOWED_ORIGINS")
CORS_ALLOW_ALL_ORIGINS = DEBUG and not CORS_ALLOWED_ORIGINS
CORS_ALLOW_HEADERS = [
    "accept",
    "accept-encoding",
    "authorization",
    "content-type",
    "dnt",
    "origin",
    "user-agent",
    "x-csrftoken",
    "x-requested-with",
    "x-tenant-key",
]
CSRF_TRUSTED_ORIGINS = env("CSRF_TRUSTED_ORIGINS")
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
USE_X_FORWARDED_HOST = True
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"
SECURE_CROSS_ORIGIN_OPENER_POLICY = "same-origin"
SECURE_HSTS_SECONDS = env("SECURE_HSTS_SECONDS")
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = False
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"


# User Model
AUTH_USER_MODEL = "users.CustomUser"

# Cache settings
CACHES = {
    "default": {
        "BACKEND": "django_redis.cache.RedisCache",
        "LOCATION": "redis://redis:6379/1",
        "OPTIONS": {"CLIENT_CLASS": "django_redis.client.DefaultClient"},
        "KEY_PREFIX": env("CACHE_PREFIX"),
    }
}
CACHE_MIDDLEWARE_SECONDS = 0

# Celery settings
CELERY_BROKER_URL = env("CELERY_BROKER_URL", default="redis://redis:6379/0")
CELERY_RESULT_BACKEND = env("CELERY_RESULT_BACKEND", default="redis://redis:6379/0")
CELERY_ACCEPT_CONTENT = ["application/json"]
CELERY_RESULT_SERIALIZER = "json"
CELERY_TASK_SERIALIZER = "json"

# Celery-beat settings
CELERY_BEAT_SCHEDULER = "django_celery_beat.schedulers:DatabaseScheduler"

# Tenant/domain and external integrations
CMS_BASE_DOMAIN = env("CMS_BASE_DOMAIN")
PUBLIC_API_URL = env("PUBLIC_API_URL", default="http://localhost:8000")
ADMIN_PANEL_REPOSITORY = env("ADMIN_PANEL_REPOSITORY", default="")
ADMIN_PANEL_DEPLOYMENT_MODE = env("ADMIN_PANEL_DEPLOYMENT_MODE")
ADMIN_PANEL_TEMPLATE_DIR = env("ADMIN_PANEL_TEMPLATE_DIR")
ADMIN_PANEL_DEPLOYMENTS_DIR = Path(env("ADMIN_PANEL_DEPLOYMENTS_DIR"))
ADMIN_PANEL_LOCAL_HOST = env("ADMIN_PANEL_LOCAL_HOST")
ADMIN_PANEL_LOCAL_PORT_START = env("ADMIN_PANEL_LOCAL_PORT_START")
ADMIN_PANEL_LOCAL_PORT_COUNT = env("ADMIN_PANEL_LOCAL_PORT_COUNT")
ADMIN_PANEL_LOCAL_DEV_COMMAND = env("ADMIN_PANEL_LOCAL_DEV_COMMAND")
ADMIN_PANEL_INTERNAL_API_URL = env("ADMIN_PANEL_INTERNAL_API_URL")
ADMIN_PANEL_DEFAULT_DOMAIN = env("ADMIN_PANEL_DEFAULT_DOMAIN")
VERCEL_TOKEN = env("VERCEL_TOKEN", default="")
VERCEL_TEAM_ID = env("VERCEL_TEAM_ID", default="")
VERCEL_PROJECT_PREFIX = env("VERCEL_PROJECT_PREFIX", default="cms")
CLOUDFLARE_API_TOKEN = env("CLOUDFLARE_API_TOKEN", default="")
CLOUDFLARE_ZONE_ID = env("CLOUDFLARE_ZONE_ID", default="")
CLOUDFLARE_ZONE_NAME = env("CLOUDFLARE_ZONE_NAME", default="")

# Brevo transactional email is delivered through Django's SMTP backend. Use a
# Brevo SMTP key here, never the Brevo API key or account password.
EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
EMAIL_HOST = env("BREVO_SMTP_HOST", default="smtp-relay.brevo.com")
EMAIL_PORT = env.int("BREVO_SMTP_PORT", default=587)
EMAIL_HOST_USER = env("BREVO_SMTP_USER", default="")
EMAIL_HOST_PASSWORD = env("BREVO_SMTP_KEY", default="")
EMAIL_USE_TLS = env.bool("BREVO_SMTP_USE_TLS", default=True)
EMAIL_USE_SSL = False
EMAIL_TIMEOUT = env.int("BREVO_SMTP_TIMEOUT", default=30)
DEFAULT_FROM_EMAIL = env(
    "BREVO_FROM_EMAIL", default="Bilzing CMS <noreply@example.com>"
)

AWS_ACCESS_KEY_ID = env("R2_ACCESS_KEY_ID", default="")
AWS_SECRET_ACCESS_KEY = env("R2_SECRET_ACCESS_KEY", default="")
AWS_STORAGE_BUCKET_NAME = env("R2_BUCKET_NAME", default="")
AWS_S3_ENDPOINT_URL = normalize_r2_endpoint(
    env("R2_ENDPOINT_URL", default=""), AWS_STORAGE_BUCKET_NAME
)
AWS_S3_CUSTOM_DOMAIN = env("R2_CUSTOM_DOMAIN", default="")
AWS_S3_REGION_NAME = "auto"
AWS_DEFAULT_ACL = None
AWS_QUERYSTRING_AUTH = env.bool("R2_QUERYSTRING_AUTH", default=False)
AWS_S3_FILE_OVERWRITE = False
STORAGES = {
    "default": {"BACKEND": "apps.cms.storage.TenantR2Storage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}

# Rest Framework
REST_FRAMEWORK = {
    "DEFAULT_PERMISSION_CLASSES": ("rest_framework.permissions.IsAuthenticated",),
    "DEFAULT_AUTHENTICATION_CLASSES": (
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ),
    "DEFAULT_THROTTLE_CLASSES": (
        "apps.cms.throttling.TenantClientThrottle",
    ),
    "EXCEPTION_HANDLER": "apps.cms.exceptions.cms_exception_handler",
    "DEFAULT_THROTTLE_RATES": {
        # Generous normal-use limits; the reverse proxy also blocks bursts.
        "tenant_api": "1200/min",
        "public_read": "600/min",
        "public_write": "120/min",
        "admin_mutation": "240/min",
        "authentication": "20/min",
        "password_recovery": "6/hour",
        "invitation": "12/hour",
    },
}

SIMPLE_JWT = {
    "CHECK_REVOKE_TOKEN": True,
    "USER_ID_FIELD": "idx",
    "USER_ID_CLAIM": "user_id",
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=15),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
}

SWAGGER_SETTINGS = {
    "SECURITY_DEFINITIONS": {
        "Bearer": {
            "type": "apiKey",
            "name": "Authorization",
            "in": "header",
            "description": "Enter: Bearer <access token>",
        },
        "TenantKey": {
            "type": "apiKey",
            "name": "X-Tenant-Key",
            "in": "header",
        },
    }
}
