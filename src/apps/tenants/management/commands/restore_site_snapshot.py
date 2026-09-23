import json

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError

from apps.tenants.models import TenantSite, TenantSiteSnapshot
from apps.tenants.site_snapshots import (
    build_site_snapshot_restore_plan,
    restore_published_site_snapshot,
)


class Command(BaseCommand):
    help = "Dry-run or explicitly restore one tenant's published site configuration snapshot."

    def add_arguments(self, parser):
        parser.add_argument("--tenant-key", required=True)
        parser.add_argument("--snapshot-revision", required=True, type=int)
        parser.add_argument(
            "--apply",
            action="store_true",
            help="Apply the restore. Without this flag, the command only prints a dry-run diff.",
        )
        parser.add_argument("--confirm-tenant-key")
        parser.add_argument("--expected-manifest-version", type=int)
        parser.add_argument("--actor-email")

    def handle(self, *args, **options):
        tenant_key = options["tenant_key"]
        revision = options["snapshot_revision"]
        if revision < 1:
            raise CommandError("Snapshot revision must be a positive integer.")
        try:
            tenant = TenantSite.objects.using("default").get(tenant_key=tenant_key)
            snapshot = TenantSiteSnapshot.objects.using("default").get(
                tenant_id=tenant.pk,
                content_revision=revision,
            )
            plan = build_site_snapshot_restore_plan(tenant, snapshot)
        except (TenantSite.DoesNotExist, TenantSiteSnapshot.DoesNotExist) as exc:
            raise CommandError("The specified tenant snapshot was not found.") from exc
        except ValidationError as exc:
            raise CommandError(str(exc)) from exc

        if not options["apply"]:
            self.stdout.write(json.dumps({"mode": "dry_run", **plan}, indent=2, sort_keys=True))
            return

        if options.get("confirm_tenant_key") != tenant.tenant_key:
            raise CommandError("Pass --confirm-tenant-key with the exact tenant key to apply.")
        expected_version = options.get("expected_manifest_version")
        if expected_version is None:
            raise CommandError("Pass --expected-manifest-version from the dry-run output to apply.")
        actor_email = options.get("actor_email")
        if not actor_email:
            raise CommandError("Pass --actor-email for an active platform staff account to audit the restore.")
        actor = get_user_model().objects.using("default").filter(
            email__iexact=actor_email,
            is_active=True,
            is_staff=True,
        ).first()
        if actor is None:
            raise CommandError("The restore actor must be an active platform staff account.")

        try:
            applied_plan, restored_snapshot = restore_published_site_snapshot(
                tenant_key=tenant.tenant_key,
                snapshot_revision=revision,
                expected_manifest_version=expected_version,
                confirm_tenant_key=options["confirm_tenant_key"],
                actor=actor,
            )
        except ValidationError as exc:
            raise CommandError(str(exc)) from exc

        tenant.refresh_from_db(using="default")
        self.stdout.write(json.dumps({
            "mode": "applied",
            "restore_plan": applied_plan,
            "restored_snapshot_revision": restored_snapshot.content_revision,
            "new_manifest_version": tenant.site_manifest_version,
        }, indent=2, sort_keys=True))
