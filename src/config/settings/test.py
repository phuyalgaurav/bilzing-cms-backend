# ruff: noqa: F403, F405

from .base import *

TESTING = True
CORS_ALLOW_ALL_ORIGINS = False
CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
CELERY_TASK_ALWAYS_EAGER = True
STORAGES["default"] = {"BACKEND": "django.core.files.storage.InMemoryStorage"}
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
SHARED_CONSUMER_REVALIDATE_URL = ""
SHARED_CONSUMER_REVALIDATE_SECRET = ""
