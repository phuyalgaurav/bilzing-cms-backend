from django.conf import settings
from django.core.management.base import BaseCommand

from apps.tenants.models import TenantSite
from apps.tenants.services.local_admin import restore_tenant_admin_locally


class Command(BaseCommand):
    help = "Restart previously provisioned local tenant admin frontends"

    def handle(self, *args, **options):
        if settings.ADMIN_PANEL_DEPLOYMENT_MODE.lower().strip() != "local":
            return

        tenants = TenantSite.objects.using("default").filter(
            provision_admin_frontend=True,
            admin_deployment_provider="local",
        ).exclude(admin_frontend_url="")
        for tenant in tenants.iterator():
            try:
                result = restore_tenant_admin_locally(
                    tenant.tenant_key, tenant.admin_frontend_url
                )
            except Exception as exc:
                self.stderr.write(
                    self.style.WARNING(
                        f"Could not restore local admin {tenant.tenant_key}: {exc}"
                    )
                )
                continue
            action = "Started" if result["started"] else "Already running"
            self.stdout.write(f"{action} {tenant.tenant_key} at {result['url']}")
