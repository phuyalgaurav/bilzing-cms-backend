from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from apps.tenants.cache_invalidation import schedule_current_tenant_cache_invalidation

from .models import ResourceTenantModel
from .resource_models import AnalyticsEvents


@receiver(post_save)
@receiver(post_delete)
def invalidate_public_resource_cache(sender, instance, **kwargs):
    if isinstance(instance, ResourceTenantModel) and not isinstance(
        instance, AnalyticsEvents
    ):
        schedule_current_tenant_cache_invalidation()
