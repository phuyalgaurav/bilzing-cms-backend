from pathlib import Path

from django.conf import settings
from django.core.management import BaseCommand, CommandError, call_command

from ...databases import register_tenant_database


class Command(BaseCommand):
    help = "Apply pending migrations to every isolated tenant SQLite database."

    def add_arguments(self, parser):
        parser.add_argument("--tenant", help="Migrate only this tenant key")

    def handle(self, *args, **options):
        root = Path(settings.TENANT_DATABASE_DIR)
        if options["tenant"]:
            paths = [root / f"{options['tenant']}.sqlite3"]
            if not paths[0].exists():
                raise CommandError(f"Tenant database does not exist: {paths[0]}")
        else:
            paths = sorted(root.glob("*.sqlite3"))
        if not paths:
            self.stdout.write(self.style.WARNING("No tenant databases found."))
            return
        failures = []
        for path in paths:
            alias = path.stem
            try:
                register_tenant_database(alias)
                call_command("migrate", database=alias, interactive=False, verbosity=1)
                self.stdout.write(self.style.SUCCESS(f"Migrated {alias}"))
            except Exception as exc:
                failures.append((alias, str(exc)))
                self.stderr.write(self.style.ERROR(f"Failed {alias}: {exc}"))
        if failures:
            raise CommandError(f"{len(failures)} tenant migration(s) failed")
