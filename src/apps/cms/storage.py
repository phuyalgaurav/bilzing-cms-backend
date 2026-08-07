from pathlib import PurePosixPath

from storages.backends.s3 import S3Storage

from apps.tenants.context import get_current_tenant_key


class TenantR2Storage(S3Storage):
    """Cloudflare R2 storage with mandatory per-tenant object prefixes."""

    default_acl = None
    file_overwrite = False

    def _tenant_name(self, name):
        tenant_key = get_current_tenant_key()
        if not tenant_key:
            raise RuntimeError("Tenant media access requires an active tenant context")
        clean_name = str(PurePosixPath(str(name).lstrip("/")))
        prefix = f"tenants/{tenant_key}/"
        return clean_name if clean_name.startswith(prefix) else f"{prefix}{clean_name}"

    def _save(self, name, content):
        return super()._save(self._tenant_name(name), content)

    def url(self, name, parameters=None, expire=None, http_method=None):
        return super().url(
            self._tenant_name(name), parameters, expire, http_method=http_method
        )

    def delete(self, name):
        return super().delete(self._tenant_name(name))

    def exists(self, name):
        return super().exists(self._tenant_name(name))

    def size(self, name):
        return super().size(self._tenant_name(name))
