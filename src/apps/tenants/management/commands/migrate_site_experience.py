import json

from django.core.management.base import BaseCommand, CommandError

from apps.tenants.experiences import validate_experience
from apps.tenants.models import TenantSite


class Command(BaseCommand):
    help = "Preview or apply an explicit tenant experience migration."

    def add_arguments(self, parser):
        parser.add_argument("--tenant", required=True, help="Exact tenant key to inspect.")
        parser.add_argument("--experience", required=True, help="Target experience ID.")
        parser.add_argument("--variant", default="default")
        parser.add_argument("--experience-settings", default="{}", help="JSON object for experience settings.")
        parser.add_argument("--apply", action="store_true", help="Write the validated target to draft state.")

    def handle(self, *args, **options):
        tenant = TenantSite.objects.filter(tenant_key=options["tenant"]).first()
        if tenant is None:
            raise CommandError(f"Unknown tenant: {options['tenant']}")
        try:
            settings = json.loads(options["experience_settings"])
            target = validate_experience({
                "id": options["experience"],
                "variant": options["variant"],
                "settings": settings,
            })
        except (ValueError, TypeError, json.JSONDecodeError) as exc:
            raise CommandError(str(exc)) from exc

        current = tenant.site_experience or {"id": "legacy", "version": 1, "variant": "default", "settings": {}}
        self.stdout.write(json.dumps({"tenant": tenant.tenant_key, "from": current, "to": target, "mode": "apply" if options["apply"] else "dry-run"}, sort_keys=True))
        if not options["apply"]:
            self.stdout.write(self.style.WARNING("Dry run only; no tenant state was changed."))
            return
        tenant.site_draft_experience = target
        tenant.save(update_fields=["site_draft_experience", "updated_at"])
        self.stdout.write(self.style.SUCCESS("Draft experience updated. Publish it through the normal site-builder workflow."))
