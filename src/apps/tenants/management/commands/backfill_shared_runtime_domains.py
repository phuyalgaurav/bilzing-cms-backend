from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.tenants.models import TenantDomain, TenantSite


class Command(BaseCommand):
    help = "Preview or apply shared demo/admin domain mappings for existing tenants."

    def add_arguments(self, parser):
        parser.add_argument(
            "--apply",
            action="store_true",
            help="Persist mappings. Without this flag the command is read-only.",
        )

    def handle(self, *args, **options):
        apply_changes = options["apply"]
        base = settings.SHARED_FRONTEND_BASE_DOMAIN
        planned = []
        collisions = []
        tenants = TenantSite.objects.using("default").all().order_by("tenant_key")
        for tenant in tenants:
            for kind, hostname in (
                (TenantDomain.DEMO, f"{tenant.tenant_key}.demo.{base}"),
                (TenantDomain.ADMIN, f"{tenant.tenant_key}.admin.{base}"),
            ):
                existing = TenantDomain.objects.using("default").filter(
                    hostname=hostname
                ).select_related("tenant").first()
                if existing and existing.tenant_id != tenant.pk:
                    collisions.append(
                        f"{hostname} belongs to {existing.tenant.tenant_key}, not {tenant.tenant_key}"
                    )
                    continue
                if existing:
                    continue
                planned.append((tenant, kind, hostname))

        if collisions:
            raise CommandError("Hostname collisions found:\n" + "\n".join(collisions))

        action = "Creating" if apply_changes else "Would create"
        for tenant, kind, hostname in planned:
            self.stdout.write(f"{action} {kind}: {hostname} -> {tenant.tenant_key}")
            if apply_changes:
                TenantDomain.objects.using("default").create(
                    tenant=tenant,
                    hostname=hostname,
                    kind=kind,
                    is_primary=True,
                    is_verified=True,
                )
        self.stdout.write(self.style.SUCCESS(
            f"{len(planned)} mapping(s) {'created' if apply_changes else 'planned'}; no collisions."
        ))
