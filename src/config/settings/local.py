# ruff: noqa: F403, F405

import socket
import sys

from .base import *

# Celery local process configuration
# If True, Celery tasks run via an active worker container.
# If False, tasks run synchronously/eagerly in-thread for easier debugging.
CELERY_PROCESS_ACTIVE = True

if not CELERY_PROCESS_ACTIVE:
    CELERY_TASK_ALWAYS_EAGER = True

# Django debug toolbar settings (enabled by default in local development)
if "test" not in sys.argv:
    INSTALLED_APPS += ["debug_toolbar"]
    MIDDLEWARE += ["debug_toolbar.middleware.DebugToolbarMiddleware"]
DEBUG_TOOLBAR_CONFIG = {
    "SHOW_TOOLBAR_CALLBACK": lambda request: True,
}
INTERNAL_IPS = ["127.0.0.1", "10.0.2.2"]
try:
    hostname, _, ips = socket.gethostbyname_ex(socket.gethostname())
    INTERNAL_IPS += [ip[:-1] + "1" for ip in ips]
except Exception:
    pass

# Local development remains functional without configured R2 credentials.
if not AWS_STORAGE_BUCKET_NAME:
    STORAGES["default"] = {"BACKEND": "django.core.files.storage.FileSystemStorage"}
MEDIA_ROOT = BASE_DIR / "media"

# Tenant domains are authorized dynamically by the CMS CORS signal.  A
# wildcard here would bypass that boundary and make the local environment
# behave differently from a deployed shared runtime.
CORS_ALLOW_ALL_ORIGINS = False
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
SESSION_COOKIE_SECURE = False
CSRF_COOKIE_SECURE = False
# Keep local startup self-contained. Supplying Brevo SMTP credentials switches
# this back to the SMTP backend inherited from base settings.
if not EMAIL_HOST_USER or not EMAIL_HOST_PASSWORD:
    EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
