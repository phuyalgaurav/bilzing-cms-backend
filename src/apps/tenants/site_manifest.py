"""Safe public manifest for the shared consumer frontend."""

from django.core.cache import cache
from django.db.models import Q
from django.utils import timezone

from apps.cms.media import MEDIA_PRESETS, collect_media_ids, public_media_dto
from apps.cms.models import MediaBlock, Navigation, Page
from apps.cms.module_api import MODULE_APIS, module_api_payload
from apps.cms.public_site import public_site_feature_payloads

from .context import tenant_context
from .databases import register_tenant_database
from .models import TenantDomain
from .experiences import (
    EXPERIENCE_SCHEMA_VERSION,
    validate_experience,
    validate_published_experience,
)
from .theme import normalized_site_theme


def _path_for_page(page):
    return "/" if page.slug == "home" else f"/{page.slug}"


def _section_list(page, layout, hero):
    configured = layout.get("pages", {}).get(_path_for_page(page), {})
    sections = configured.get("sections") if isinstance(configured, dict) else None
    if isinstance(sections, list):
        return [
            {
                **section,
                **({
                    "type": "custom_hero" if hero.get("mode") == "custom" else "hero",
                    "variant": hero.get("variant", section.get("variant", "centered")),
                    "title": hero.get("title", section.get("title", "")),
                    "body": hero.get("body", section.get("body", "")),
                    "bundleUrl": hero.get("bundle_url", section.get("bundleUrl", "")),
                    "props": {**section.get("props", {}), **hero},
                } if section.get("type") in {"hero", "custom_hero"} else {}),
            }
            for section in sections
        ]
    body = page.content.get("body", "") if isinstance(page.content, dict) else page.content
    return [{"id": f"page-{page.slug}", "type": "rich_text", "body": body}]


def _configured_feature_pages(features, layout, hero, existing_paths):
    """Materialize configured nested feature routes without fake Page records."""
    pages = layout.get("pages", {}) if isinstance(layout, dict) else {}
    output = []
    for feature in features:
        path = feature["path"]
        configured = pages.get(path)
        if path in existing_paths or not isinstance(configured, dict):
            continue
        sections = configured.get("sections", [])
        if not isinstance(sections, list):
            sections = []
        normalized_sections = []
        for section in sections:
            normalized = dict(section)
            if section.get("type") in {"hero", "custom_hero"}:
                normalized.update(
                    {
                        "type": "custom_hero" if hero.get("mode") == "custom" else "hero",
                        "variant": hero.get("variant", section.get("variant", "centered")),
                        "title": hero.get("title", section.get("title", "")),
                        "body": hero.get("body", section.get("body", "")),
                        "bundleUrl": hero.get("bundle_url", section.get("bundleUrl", "")),
                        "props": {**section.get("props", {}), **hero},
                    }
                )
            normalized_sections.append(normalized)
        output.append(
            {
                "path": path,
                "title": feature["title"],
                "excerpt": feature["description"],
                "seo": configured.get("seo", {}) if isinstance(configured.get("seo"), dict) else {},
                "sections": normalized_sections,
            }
        )
    return output


def _navigation_with_feature_pages(navigation, features, layout):
    """Append only feature routes explicitly approved for global navigation."""
    output = dict(navigation)
    main = list(output.get("main", []))
    known_paths = {
        item.get("href") for item in main if isinstance(item, dict)
    }
    layout_pages = layout.get("pages", {}) if isinstance(layout, dict) else {}
    for feature in features:
        configured = layout_pages.get(feature["path"], {})
        if not isinstance(configured, dict):
            configured = {}
        if configured.get("show_in_navigation") is not True:
            continue
        if feature["path"] in known_paths:
            continue
        main.append(
            {
                "label": str(
                    configured.get("navigation_label") or feature["title"]
                ),
                "href": feature["path"],
            }
        )
        known_paths.add(feature["path"])
    output["main"] = main
    return output


def build_site_manifest(tenant, preview=False):
    """Aggregate shell and composition data without exposing private CMS fields."""
    cache_key = f"site_manifest:{tenant.tenant_key}:{tenant.site_manifest_version}"
    cached = None if preview else cache.get(cache_key)
    if cached is not None:
        return cached

    alias = register_tenant_database(tenant.tenant_key)
    layout_value = tenant.site_draft_layout if preview else tenant.site_layout
    layout = layout_value if isinstance(layout_value, dict) else {}
    navigation_options = layout.get("navigation", {})
    if not isinstance(navigation_options, dict):
        navigation_options = {}
    hero = (tenant.site_draft_hero if preview else tenant.site_hero) or {}
    experience = (
        validate_experience(tenant.site_draft_experience, allow_unshipped=True)
        if preview
        else validate_published_experience(
            tenant.site_experience, previous=tenant.site_experience
        )
    )
    features = public_site_feature_payloads(tenant, layout)
    with tenant_context(tenant.tenant_key):
        pages = list(
            Page.objects.using(alias)
            .filter(**({} if preview else {"status": Page.STATUS_PUBLISHED}))
            .order_by("slug")
        )
        navigation = {
            item.slug: item.items
            for item in Navigation.objects.using(alias).all().order_by("slug")
        }
        referenced_media_ids = collect_media_ids(layout) | collect_media_ids(hero)
        media = {
            str(item.asset_id): public_media_dto(item)
            for item in MediaBlock.objects.using(alias).filter(
                asset_id__in=referenced_media_ids,
                status=MediaBlock.STATUS_ACTIVE,
            ).exclude(
                rights_status__in=(
                    MediaBlock.RIGHTS_RESTRICTED,
                    MediaBlock.RIGHTS_EXPIRED,
                )
            ).filter(
                Q(rights_expires_at__isnull=True)
                | Q(rights_expires_at__gte=timezone.localdate())
            )
        }
    navigation = _navigation_with_feature_pages(navigation, features, layout)

    canonical_domain = (
        tenant.domains.filter(
            is_verified=True,
            is_primary=True,
            kind=TenantDomain.CUSTOM,
        ).values_list("hostname", flat=True).first()
        or tenant.domains.filter(
            is_verified=True,
            is_primary=True,
            kind=TenantDomain.DEMO,
        ).values_list("hostname", flat=True).first()
        or tenant.domain
    )
    content_pages = [
        {
            "path": _path_for_page(page),
            "title": page.title,
            "excerpt": page.excerpt,
            "seo": page.seo if isinstance(page.seo, dict) else {},
            "sections": _section_list(page, layout, hero),
        }
        for page in pages
    ]
    feature_pages = _configured_feature_pages(
        features, layout, hero, {page["path"] for page in content_pages}
    )
    manifest = {
        "schema_version": EXPERIENCE_SCHEMA_VERSION,
        "version": tenant.site_manifest_version,
        "experience": experience,
        "site": {
            "tenant_key": tenant.tenant_key,
            "name": tenant.name,
            "canonical_domain": canonical_domain,
            "active": tenant.is_active,
            "access": tenant.site_access,
        },
        "preview": preview,
        "branding": tenant.admin_theme,
        "theme": normalized_site_theme(
            tenant.site_draft_theme if preview else tenant.site_theme,
            tenant.admin_theme,
        ),
        "navigation": navigation,
        "navigation_options": {
            "directory_enabled": navigation_options.get("directory_enabled") is True,
        },
        "footer": (tenant.site_draft_footer if preview else tenant.site_footer) or {},
        "seo": (tenant.site_draft_seo if preview else tenant.site_seo) or {},
        "hero": hero,
        "media": media,
        "media_presets": MEDIA_PRESETS,
        "pages": [*content_pages, *feature_pages],
        "features": features,
        "modules": [
            module_api_payload(module_key, public=True, tenant=tenant, experience=experience)
            for module_key in tenant.enabled_modules
            if module_key in MODULE_APIS
            and module_api_payload(module_key, public=True, tenant=tenant, experience=experience)["resources"]
        ],
    }
    if not preview:
        cache.set(cache_key, manifest, timeout=300)
    return manifest


def invalidate_site_manifest(tenant):
    """Versioned cache keys make invalidation safe across concurrent requests."""
    tenant.site_manifest_version += 1
    tenant.save(update_fields=["site_manifest_version", "updated_at"])
