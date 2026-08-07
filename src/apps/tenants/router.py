from .context import get_current_tenant_key
from .databases import register_tenant_database


class TenantDatabaseRouter:
    """Route the entire CMS app to tenant files and all other apps globally."""

    def db_for_read(self, model, **hints):
        if model._meta.app_label == "cms":
            key = get_current_tenant_key()
            if not key:
                raise RuntimeError(
                    f"Tenant model {model.__name__} was accessed without tenant context"
                )
            return register_tenant_database(key)
        return "default"

    def db_for_write(self, model, **hints):
        return self.db_for_read(model, **hints)

    def allow_relation(self, obj1, obj2, **hints):
        if obj1._state.db and obj2._state.db:
            return obj1._state.db == obj2._state.db
        return None

    def allow_migrate(self, db, app_label, model_name=None, **hints):
        if db == "default":
            return app_label != "cms"
        return app_label == "cms"
