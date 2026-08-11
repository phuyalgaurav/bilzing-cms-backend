"""Irreversible cleanup for a tenant selected for deletion by a control-plane admin."""

from django.core.files.storage import default_storage
from django.db import connections
from django.db.models import FileField

from apps.cms.models import CmsRecordAttachment, MediaBlock
from apps.cms.resource_models import RESOURCE_MODELS
from apps.users.models import CustomUser

from ..context import tenant_context
from ..databases import register_tenant_database, tenant_database_path
from ..models import TenantSite
from .admin_frontend import delete_tenant_admin


def _tenant_models():
    return (MediaBlock, CmsRecordAttachment, *RESOURCE_MODELS.values())


def _tenant_file_names(tenant_key):
    path = tenant_database_path(tenant_key)
    if not path.exists():
        return []
    alias = register_tenant_database(tenant_key)
    names = []
    with tenant_context(tenant_key):
        for model in _tenant_models():
            for field in model._meta.fields:
                if isinstance(field, FileField):
                    names.extend(
                        value
                        for value in model.objects.using(alias).values_list(
                            field.name, flat=True
                        )
                        if value
                    )
    return names


def _tenant_member_emails(tenant_key):
    path = tenant_database_path(tenant_key)
    if not path.exists():
        return set()
    from apps.cms.models import TenantMember

    alias = register_tenant_database(tenant_key)
    with tenant_context(tenant_key):
        return set(
            TenantMember.objects.using(alias).values_list("email", flat=True)
        )


def _delete_tenant_storage(tenant_key, names):
    with tenant_context(tenant_key):
        for name in names:
            default_storage.delete(name)

        # R2 objects are namespaced by tenant. Remove orphaned uploads as well as
        # files currently referenced by CMS records.
        connection = getattr(default_storage, "connection", None)
        bucket_name = getattr(default_storage, "bucket_name", None)
        if connection is not None and bucket_name:
            connection.Bucket(bucket_name).objects.filter(
                Prefix=f"tenants/{tenant_key}/"
            ).delete()


def _delete_tenant_database(tenant_key):
    path = tenant_database_path(tenant_key)
    if tenant_key in connections.databases:
        connections[tenant_key].close()
        del connections[tenant_key]
        del connections.databases[tenant_key]
    for candidate in (path, path.with_name(f"{path.name}-wal"), path.with_name(f"{path.name}-shm")):
        candidate.unlink(missing_ok=True)


def _has_other_membership(email, excluded_tenant_key):
    from apps.cms.models import TenantMember

    tenants = TenantSite.objects.using("default").exclude(
        tenant_key=excluded_tenant_key
    )
    for tenant in tenants.iterator():
        if not tenant_database_path(tenant.tenant_key).exists():
            continue
        alias = register_tenant_database(tenant.tenant_key)
        with tenant_context(tenant.tenant_key):
            if TenantMember.objects.using(alias).filter(email__iexact=email).exists():
                return True
    return False


def _delete_orphaned_users(tenant_key, emails):
    for email in emails:
        user = CustomUser.objects.using("default").filter(email__iexact=email).first()
        if user and not user.is_staff and not user.is_superuser and not _has_other_membership(
            email, tenant_key
        ):
            user.delete(using="default")


def delete_tenant_resources(tenant):
    """Remove deployment, DNS, tenant media/database, and unshared logins."""
    if tenant.admin_deployment_provider or tenant.provision_admin_frontend:
        delete_tenant_admin(tenant)

    file_names = _tenant_file_names(tenant.tenant_key)
    member_emails = _tenant_member_emails(tenant.tenant_key)
    member_emails.add(tenant.admin_email.lower())
    _delete_tenant_storage(tenant.tenant_key, file_names)
    _delete_tenant_database(tenant.tenant_key)
    _delete_orphaned_users(tenant.tenant_key, member_emails)
