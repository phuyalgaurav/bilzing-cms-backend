import logging

import requests
from django.conf import settings
from django.db import transaction

from .models import TenantDomain, TenantSite

logger = logging.getLogger(__name__)


def public_hostnames(tenant_key):
    return list(
        TenantDomain.objects.using("default")
        .filter(
            tenant__tenant_key=tenant_key,
            is_verified=True,
        )
        .exclude(kind=TenantDomain.ADMIN)
        .values_list("hostname", flat=True)
    )


def notify_shared_consumer_cache(tenant_key, hostnames=None):
    """Expire one tenant's consumer cache; failures fall back to cache TTLs."""
    url = settings.SHARED_CONSUMER_REVALIDATE_URL
    secret = settings.SHARED_CONSUMER_REVALIDATE_SECRET
    if not url or not secret or not tenant_key:
        return False
    resolved_hostnames = public_hostnames(tenant_key) if hostnames is None else list(hostnames)
    try:
        response = requests.post(
            url,
            headers={"Authorization": f"Bearer {secret}"},
            json={"tenant_key": tenant_key, "hostnames": resolved_hostnames},
            timeout=settings.SHARED_CONSUMER_REVALIDATE_TIMEOUT,
        )
        response.raise_for_status()
        return True
    except requests.RequestException as exc:
        logger.warning("Shared consumer cache revalidation failed for %s: %s", tenant_key, exc)
        return False


def schedule_shared_consumer_cache_invalidation(tenant_key, hostnames=None):
    transaction.on_commit(
        lambda: notify_shared_consumer_cache(tenant_key, hostnames=hostnames)
    )


def schedule_current_tenant_cache_invalidation():
    from .context import get_current_tenant_key

    tenant_key = get_current_tenant_key()
    if tenant_key and TenantSite.objects.using("default").filter(
        tenant_key=tenant_key, is_active=True
    ).exists():
        schedule_shared_consumer_cache_invalidation(tenant_key)
