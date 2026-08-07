from urllib.parse import urlsplit

from corsheaders.signals import check_request_enabled
from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import TenantSite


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
    query = Q(domain__iexact=host) | Q(admin_frontend_url__iexact=origin)

    base_domain = settings.CMS_BASE_DOMAIN.lower().strip(".")
    suffix = f".{base_domain}"
    if host.endswith(suffix):
        subdomain = host[: -len(suffix)]
        if subdomain and "." not in subdomain:
            query |= Q(tenant_key=subdomain)

    return TenantSite.objects.using("default").filter(query, is_active=True).exists()


@receiver(post_save, sender=TenantSite)
def queue_tenant_provisioning(sender, instance, created, **kwargs):
    if created:
        from .tasks import provision_tenant_task

        transaction.on_commit(lambda: provision_tenant_task.delay(instance.pk))
