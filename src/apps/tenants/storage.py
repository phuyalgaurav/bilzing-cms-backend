"""Storage for tenant branding managed from the global Django control plane."""

from storages.backends.s3 import S3Storage


class TenantBrandingStorage(S3Storage):
    """Store tenant branding in R2 without requiring tenant request context.

    Tenant-owned CMS records use ``TenantR2Storage`` and discover their prefix
    from the request. TenantSite exists in the global database, so its image
    paths already contain the tenant prefix before they reach this storage.
    """

    default_acl = None
    file_overwrite = False
