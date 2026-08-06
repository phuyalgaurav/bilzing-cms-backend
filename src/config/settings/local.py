import socket

from .base import *

# Celery local process configuration
# If True, Celery tasks run via an active worker container.
# If False, tasks run synchronously/eagerly in-thread for easier debugging.
CELERY_PROCESS_ACTIVE = True

if not CELERY_PROCESS_ACTIVE:
    CELERY_TASK_ALWAYS_EAGER = True

# Django debug toolbar settings (enabled by default in local development)
INSTALLED_APPS += ["debug_toolbar"]
MIDDLEWARE += [
    "debug_toolbar.middleware.DebugToolbarMiddleware",
]
DEBUG_TOOLBAR_CONFIG = {
    "SHOW_TOOLBAR_CALLBACK": lambda request: True,
}
INTERNAL_IPS = ["127.0.0.1", "10.0.2.2"]
try:
    hostname, _, ips = socket.gethostbyname_ex(socket.gethostname())
    INTERNAL_IPS += [ip[:-1] + "1" for ip in ips]
except Exception:
    pass
