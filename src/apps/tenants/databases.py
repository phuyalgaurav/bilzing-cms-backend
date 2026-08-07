import re
from pathlib import Path

from django.conf import settings
from django.db import connections

TENANT_KEY_PATTERN = re.compile(r"^[a-z0-9][a-z0-9-]{1,61}[a-z0-9]$")


def tenant_database_path(tenant_key):
    if not TENANT_KEY_PATTERN.fullmatch(tenant_key or ""):
        raise ValueError("Invalid tenant key")
    root = Path(settings.TENANT_DATABASE_DIR).resolve()
    path = (root / f"{tenant_key}.sqlite3").resolve()
    if path.parent != root:
        raise ValueError("Tenant database path escaped its configured directory")
    return path


def register_tenant_database(tenant_key):
    """Register and return a safe Django database alias for a tenant file."""
    path = tenant_database_path(tenant_key)
    if tenant_key not in connections.databases:
        database = connections.databases["default"].copy()
        database.update(
            {
                "ENGINE": "django.db.backends.sqlite3",
                "NAME": path,
                "OPTIONS": {"timeout": settings.SQLITE_TIMEOUT},
                "ATOMIC_REQUESTS": False,
                "CONN_MAX_AGE": 0,
                "CONN_HEALTH_CHECKS": False,
                "USER": "",
                "PASSWORD": "",
                "HOST": "",
                "PORT": "",
                "TEST": {
                    "CHARSET": None,
                    "COLLATION": None,
                    "MIGRATE": True,
                    "MIRROR": None,
                    "NAME": None,
                },
            }
        )
        connections.databases[tenant_key] = database
    return tenant_key
