from urllib.parse import urlsplit

from corsheaders.signals import check_request_enabled
from django.conf import settings
from django.db import transaction
from django.db.models import F
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from apps.cms.models import MediaBlock, Navigation, Page

from .cache_invalidation import (
    public_hostnames,
    schedule_shared_consumer_cache_invalidation,
)
from .context import get_current_tenant_key
from .models import TenantDomain, TenantSite


@receiver(check_request_enabled)
def allow_active_tenant_cors_origin(sender, request, **kwargs):
    """Allow browser origins registered to an active tenant in PostgreSQL."""
    origin = request.headers.get("Origin", "").strip().rstrip("/")
    try:
        parsed = urlsplit(origin)
    except ValueError:
        return False
    if parsed.scheme not in ({"http", "https"} if settings.DEBUG else {"https"}):
        return False
    if not parsed.hostname or parsed.path not in ("", "/"):
        return False

    host = parsed.hostname.lower().rstrip(".")
    return TenantDomain.objects.using("default").filter(
        hostname=host, is_verified=True, tenant__is_active=True
    ).exists()


@receiver(post_save, sender=TenantSite)
def queue_tenant_provisioning(sender, instance, created, **kwargs):
    if created and not getattr(instance, "_provision_synchronously", False):
        from .tasks import provision_tenant_task

        transaction.on_commit(lambda: provision_tenant_task.delay(instance.pk))


@receiver(post_save, sender=TenantSite)
def invalidate_consumer_for_public_tenant_change(sender, instance, created, update_fields=None, **kwargs):
    public_fields = {
        "enabled_modules", "admin_theme", "site_layout", "site_seo",
        "site_footer", "site_hero", "site_theme", "site_access",
        "site_access_version", "is_active", "domain",
    }
    if created or update_fields is None or public_fields.intersection(update_fields):
        schedule_shared_consumer_cache_invalidation(instance.tenant_key)


def _bump_manifest_for_public_shell_change(**kwargs):
    tenant_key = get_current_tenant_key()
    if tenant_key:
        TenantSite.objects.using("default").filter(tenant_key=tenant_key).update(
            site_manifest_version=F("site_manifest_version") + 1
        )
        schedule_shared_consumer_cache_invalidation(tenant_key)


post_save.connect(_bump_manifest_for_public_shell_change, sender=Page)
post_delete.connect(_bump_manifest_for_public_shell_change, sender=Page)
post_save.connect(_bump_manifest_for_public_shell_change, sender=Navigation)
post_delete.connect(_bump_manifest_for_public_shell_change, sender=Navigation)
post_save.connect(_bump_manifest_for_public_shell_change, sender=MediaBlock)
post_delete.connect(_bump_manifest_for_public_shell_change, sender=MediaBlock)


@receiver(post_save, sender=TenantDomain)
@receiver(post_delete, sender=TenantDomain)
def bump_manifest_for_domain_change(sender, instance, **kwargs):
    tenant_key = (
        TenantSite.objects.using("default")
        .filter(pk=instance.tenant_id)
        .values_list("tenant_key", flat=True)
        .first()
    )
    TenantSite.objects.using("default").filter(pk=instance.tenant_id).update(
        site_manifest_version=F("site_manifest_version") + 1
    )
    if tenant_key:
        hostnames = public_hostnames(tenant_key)
        if instance.kind != TenantDomain.ADMIN and instance.hostname not in hostnames:
            hostnames.append(instance.hostname)
        schedule_shared_consumer_cache_invalidation(tenant_key, hostnames=hostnames)
