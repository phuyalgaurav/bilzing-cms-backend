"""Immutable, versioned snapshots of public-site configuration."""

import copy

from django.db import transaction
from django.core.exceptions import ValidationError

from .models import (
    DeploymentLog,
    TenantSite,
    TenantSiteSnapshot,
    site_snapshot_checksum,
)

SITE_SNAPSHOT_SCHEMA_VERSION = 1
SNAPSHOT_CONFIGURATION_FIELDS = (
    "site_experience",
    "site_theme",
    "site_layout",
    "site_seo",
    "site_footer",
    "site_hero",
)


@transaction.atomic(using="default")
def create_published_site_snapshot(tenant, actor=None):
    """Capture the saved live configuration with a per-tenant monotonic revision.

    Call this only after a validated publication. The control-plane row lock
    serializes revisions for one tenant; tenant CMS data and media are not
    copied into this snapshot.
    """
    current = TenantSite.objects.using("default").select_for_update().get(pk=tenant.pk)
    previous_revision = (
        TenantSiteSnapshot.objects.using("default")
        .filter(tenant_id=current.pk)
        .order_by("-content_revision")
        .values_list("content_revision", flat=True)
        .first()
        or 0
    )
    configuration = {
        name: copy.deepcopy(getattr(current, name))
        for name in SNAPSHOT_CONFIGURATION_FIELDS
    }
    actor_id = (
        getattr(actor, "pk", None)
        if actor is not None and getattr(actor, "is_authenticated", False)
        else None
    )
    return TenantSiteSnapshot.objects.using("default").create(
        tenant=current,
        schema_version=SITE_SNAPSHOT_SCHEMA_VERSION,
        content_revision=previous_revision + 1,
        configuration=configuration,
        created_by_id=actor_id,
    )


def _layout_routes(layout):
    pages = layout.get("pages", {}) if isinstance(layout, dict) else {}
    return set(pages) if isinstance(pages, dict) else set()


def _media_ids(configuration):
    from apps.cms.media import collect_media_ids

    return collect_media_ids(configuration)


def build_site_snapshot_restore_plan(tenant, snapshot):
    """Validate an exact same-tenant snapshot and return a content-safe diff."""
    if snapshot.tenant_id != tenant.pk:
        raise ValidationError("The selected snapshot belongs to a different tenant.")
    if snapshot.schema_version != SITE_SNAPSHOT_SCHEMA_VERSION:
        raise ValidationError("This site snapshot schema version is not supported.")
    configuration = snapshot.configuration
    if not isinstance(configuration, dict) or set(configuration) != set(
        SNAPSHOT_CONFIGURATION_FIELDS
    ):
        raise ValidationError("The saved snapshot does not match the supported site configuration contract.")
    try:
        checksum = site_snapshot_checksum(configuration)
    except (TypeError, ValueError) as exc:
        raise ValidationError("The saved snapshot configuration is invalid.") from exc
    if checksum != snapshot.checksum:
        raise ValidationError("The saved site snapshot checksum does not match its configuration.")
    if any(not isinstance(configuration[field], dict) for field in SNAPSHOT_CONFIGURATION_FIELDS):
        raise ValidationError("Every saved site configuration value must be a JSON object.")

    # Import at call time to avoid a models/views import cycle during Django
    # app startup. These are the same validators used by normal publication.
    from apps.cms.views import SiteBuilderView
    from .theme import validate_site_theme
    from .experiences import validate_published_experience

    validate_published_experience(
        configuration["site_experience"], previous=tenant.site_experience
    )
    SiteBuilderView._validate_layout(configuration["site_layout"])
    SiteBuilderView._validate_hero_for_publish(configuration["site_hero"])
    validate_site_theme(configuration["site_theme"], tenant.site_theme or {})
    SiteBuilderView._validate_media_references(
        tenant,
        configuration["site_layout"],
        configuration["site_hero"],
    )

    changed_fields = [
        field
        for field in SNAPSHOT_CONFIGURATION_FIELDS
        if getattr(tenant, field) != configuration[field]
    ]
    current_routes = _layout_routes(tenant.site_layout or {})
    target_routes = _layout_routes(configuration["site_layout"])
    current_media = _media_ids({
        "layout": tenant.site_layout or {},
        "hero": tenant.site_hero or {},
    })
    target_media = _media_ids({
        "layout": configuration["site_layout"],
        "hero": configuration["site_hero"],
    })
    return {
        "tenant_key": tenant.tenant_key,
        "snapshot_id": snapshot.pk,
        "snapshot_revision": snapshot.content_revision,
        "schema_version": snapshot.schema_version,
        "checksum": snapshot.checksum,
        "expected_manifest_version": tenant.site_manifest_version,
        "changed_fields": changed_fields,
        "current_experience": tenant.site_experience,
        "target_experience": configuration["site_experience"],
        "added_routes": sorted(target_routes - current_routes),
        "removed_routes": sorted(current_routes - target_routes),
        "added_media_ids": sorted(target_media - current_media),
        "removed_media_ids": sorted(current_media - target_media),
        "draft_configuration_will_change": False,
    }


@transaction.atomic(using="default")
def restore_published_site_snapshot(
    *,
    tenant_key,
    snapshot_revision,
    expected_manifest_version,
    confirm_tenant_key,
    actor,
):
    """Restore a validated snapshot to live site config, leaving drafts alone."""
    tenant = (
        TenantSite.objects.using("default")
        .select_for_update()
        .get(tenant_key=tenant_key)
    )
    if confirm_tenant_key != tenant.tenant_key:
        raise ValidationError("Confirm the exact tenant key before applying a restore.")
    if expected_manifest_version is None:
        raise ValidationError("An expected manifest version is required to prevent a stale restore.")
    if tenant.site_manifest_version != expected_manifest_version:
        raise ValidationError("The tenant changed after the dry run; inspect a fresh restore diff.")
    snapshot = TenantSiteSnapshot.objects.using("default").select_for_update().get(
        tenant_id=tenant.pk,
        content_revision=snapshot_revision,
    )
    plan = build_site_snapshot_restore_plan(tenant, snapshot)
    if not plan["changed_fields"]:
        raise ValidationError("The live site already matches this snapshot; no restore was applied.")

    for field in SNAPSHOT_CONFIGURATION_FIELDS:
        setattr(tenant, field, copy.deepcopy(snapshot.configuration[field]))
    tenant.save(
        using="default",
        update_fields=[*SNAPSHOT_CONFIGURATION_FIELDS, "updated_at"],
    )
    restored_snapshot = create_published_site_snapshot(tenant, actor)
    changed = ", ".join(plan["changed_fields"])
    DeploymentLog.objects.using("default").create(
        tenant=tenant,
        status="site_restore",
        message=(
            f"Restored published site snapshot revision {snapshot.content_revision}; "
            f"recorded new revision {restored_snapshot.content_revision}; "
            f"changed fields: {changed}. Draft configuration was left unchanged."
        ),
        external_id=f"site-snapshot:{snapshot.pk}",
    )
    return plan, restored_snapshot
