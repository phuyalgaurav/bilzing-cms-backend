"""Canonical metadata and public references for tenant-owned media."""

import hashlib
import json
import uuid
from copy import deepcopy
from pathlib import Path
from urllib.parse import urljoin

from django.conf import settings
from django.utils import timezone
from PIL import Image, UnidentifiedImageError
from rest_framework import serializers

TECHNICAL_METADATA_FIELDS = frozenset(
    {
        "checksum_sha256",
        "content_type",
        "dominant_color",
        "height",
        "kind",
        "original_name",
        "size",
        "width",
    }
)

LEGACY_IMAGE_KEYS = frozenset(
    {"cover_image", "image", "image_url", "photo", "src", "thumbnail"}
)
PLACEMENT_FIELDS = frozenset(
    {"alt", "alt_text", "caption", "decorative", "focal_point", "media_id", "preset"}
)

MEDIA_PRESETS = {
    "hero": {
        "key": "hero",
        "label": "Hero image",
        "role": "Identity image at the start of a page",
        "aspect_ratio": "16 / 9",
        "min_width": 1600,
        "min_height": 900,
        "sizes": "(max-width: 800px) 100vw, 50vw",
        "fit": "cover",
        "priority": True,
    },
    "editorial_wide": {
        "key": "editorial_wide",
        "label": "Wide editorial image",
        "role": "Evidence supporting the surrounding page content",
        "aspect_ratio": "3 / 2",
        "min_width": 1200,
        "min_height": 800,
        "sizes": "(max-width: 900px) 100vw, 1200px",
        "fit": "cover",
        "priority": False,
    },
    "card": {
        "key": "card",
        "label": "Card image",
        "role": "Scannable thumbnail for a content collection",
        "aspect_ratio": "4 / 3",
        "min_width": 800,
        "min_height": 600,
        "sizes": "(max-width: 700px) 100vw, (max-width: 1100px) 50vw, 33vw",
        "fit": "cover",
        "priority": False,
    },
    "portrait": {
        "key": "portrait",
        "label": "Portrait",
        "role": "Person-led profile or team photograph",
        "aspect_ratio": "4 / 5",
        "min_width": 800,
        "min_height": 1000,
        "sizes": "(max-width: 700px) 100vw, 33vw",
        "fit": "cover",
        "priority": False,
    },
    "gallery": {
        "key": "gallery",
        "label": "Gallery image",
        "role": "Visual item in an image-led collection",
        "aspect_ratio": "4 / 3",
        "min_width": 1000,
        "min_height": 750,
        "sizes": "(max-width: 700px) 100vw, 33vw",
        "fit": "cover",
        "priority": False,
    },
    "logo": {
        "key": "logo",
        "label": "Logo",
        "role": "Brand mark shown without photographic cropping",
        "aspect_ratio": "2 / 1",
        "min_width": 400,
        "min_height": 200,
        "sizes": "240px",
        "fit": "contain",
        "priority": False,
    },
    "social_share": {
        "key": "social_share",
        "label": "Social sharing image",
        "role": "Link preview used by social and messaging services",
        "aspect_ratio": "1200 / 630",
        "min_width": 1200,
        "min_height": 630,
        "sizes": "1200px",
        "fit": "cover",
        "priority": False,
    },
}


def media_preset(value, section_type=""):
    """Resolve a placement preset without relying on a tenant or page slug."""
    key = str(value or "").strip()
    if key not in MEDIA_PRESETS:
        key = (
            "hero"
            if section_type in {"hero", "custom_hero"}
            else "card"
            if section_type in {"grid", "feature_grid", "news", "team"}
            else "editorial_wide"
        )
    return MEDIA_PRESETS[key]


def media_preset_warnings(asset, preset):
    if isinstance(asset, dict):
        width = asset.get("width")
        height = asset.get("height")
    else:
        metadata = asset.metadata if asset and isinstance(asset.metadata, dict) else {}
        width = metadata.get("width")
        height = metadata.get("height")
    if not isinstance(width, int) or not isinstance(height, int):
        return ["Image dimensions are unavailable; verify the crop before publishing."]
    warnings = []
    if width < preset["min_width"] or height < preset["min_height"]:
        warnings.append(
            f"Source is {width}×{height}px; this role recommends at least "
            f"{preset['min_width']}×{preset['min_height']}px."
        )
    return warnings


def media_rights_error(asset):
    """Return a safe publishing error for restricted or expired media."""
    status = getattr(asset, "rights_status", "unknown")
    expires_at = getattr(asset, "rights_expires_at", None)
    if status == "restricted":
        return "Publishing is blocked because this asset is rights-restricted."
    if status == "expired" or (expires_at and expires_at < timezone.localdate()):
        return "Publishing is blocked because this asset's permission has expired."
    return ""


def media_public_approval_error(asset, *, allowed_kinds):
    """Require an active, rights-cleared asset before exposing public downloads."""
    from .models import MediaBlock

    if not asset:
        return "Choose a media-library file before publishing."
    if getattr(asset, "status", None) != MediaBlock.STATUS_ACTIVE:
        return "Only active media-library assets can be published."
    metadata = asset.metadata if isinstance(asset.metadata, dict) else {}
    if metadata.get("kind") not in set(allowed_kinds):
        return "Choose an approved file type for this public attachment."
    if asset.rights_status != MediaBlock.RIGHTS_CLEARED:
        return "Documented, cleared media permission is required before publishing."
    return media_rights_error(asset)


def media_rights_warnings(asset):
    status = asset.get("rights_status", "unknown") if isinstance(asset, dict) else getattr(asset, "rights_status", "unknown")
    if status == "unknown":
        return ["Rights are not documented for this asset; confirm permission before publishing."]
    return []


def inspect_media_file(uploaded_file):
    """Inspect bytes server-side and leave the file ready for storage."""
    checksum = hashlib.sha256()
    for chunk in uploaded_file.chunks():
        checksum.update(chunk)
    uploaded_file.seek(0)

    metadata = {
        "checksum_sha256": checksum.hexdigest(),
        "content_type": "application/octet-stream",
        "kind": "document",
        "original_name": Path(uploaded_file.name).name,
        "size": uploaded_file.size,
    }
    reported_type = getattr(uploaded_file, "content_type", "") or ""

    try:
        with Image.open(uploaded_file) as image:
            width, height = image.size
            image_format = image.format
            image.verify()
        uploaded_file.seek(0)
        with Image.open(uploaded_file) as image:
            sample = image.convert("RGB").resize((1, 1), Image.Resampling.BOX)
            red, green, blue = sample.getpixel((0, 0))
        metadata.update(
            {
                "content_type": Image.MIME.get(
                    image_format, reported_type or "application/octet-stream"
                ),
                "dominant_color": f"#{red:02x}{green:02x}{blue:02x}",
                "height": height,
                "kind": "image",
                "width": width,
            }
        )
    except (Image.DecompressionBombError, OSError, UnidentifiedImageError):
        uploaded_file.seek(0)
        header = uploaded_file.read(4096).lstrip()
        if b"<svg" in header.lower():
            metadata.update({"content_type": "image/svg+xml", "kind": "image"})
        elif header.startswith(b"%PDF-"):
            metadata["content_type"] = "application/pdf"
        elif reported_type.startswith("image/"):
            raise serializers.ValidationError(
                {"file": "The uploaded file is not a valid image."}
            )
    finally:
        uploaded_file.seek(0)

    return metadata


def collect_media_ids(value):
    """Return all canonical media IDs referenced by nested CMS composition data."""
    references = set()
    if isinstance(value, dict):
        media_id = value.get("media_id")
        if isinstance(media_id, str) and media_id:
            try:
                references.add(str(uuid.UUID(media_id)))
            except ValueError:
                pass
        for nested in value.values():
            references.update(collect_media_ids(nested))
    elif isinstance(value, list):
        for nested in value:
            references.update(collect_media_ids(nested))
    return references


def _placement_id(root, path):
    encoded = json.dumps([root, *path], separators=(",", ":"), ensure_ascii=False)
    return f"{root}-{hashlib.sha256(encoded.encode('utf-8')).hexdigest()[:20]}"


def _walk_media_targets(value, root, path, context, output, seen):
    if isinstance(value, dict):
        is_media_target = bool(
            value.get("media_id")
            or LEGACY_IMAGE_KEYS.intersection(value)
        )
        if is_media_target and path not in seen:
            seen.add(path)
            output[_placement_id(root, path)] = {
                **context,
                "root": root,
                "path": path,
                "target": value,
                "preset": media_preset(value.get("preset"), context["section_type"]),
            }
        for key, nested in value.items():
            _walk_media_targets(
                nested,
                root,
                (*path, key),
                {**context, "detail": str(key).replace("_", " ").title()},
                output,
                seen,
            )
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _walk_media_targets(
                nested,
                root,
                (*path, index),
                {**context, "detail": f"Item {index + 1}"},
                output,
                seen,
            )


def site_media_placement_targets(layout, hero):
    """Return stable, server-derived editable image placements.

    The opaque IDs are recomputed for every request; clients never submit raw
    JSON paths and therefore cannot edit unrelated site composition fields.
    """
    output = {}
    seen = set()
    pages = layout.get("pages", {}) if isinstance(layout, dict) else {}
    if isinstance(pages, dict):
        for page_path, page in pages.items():
            sections = page.get("sections", []) if isinstance(page, dict) else []
            if not isinstance(sections, list):
                continue
            for index, section in enumerate(sections):
                if not isinstance(section, dict):
                    continue
                section_id = str(section.get("id") or f"section-{index + 1}")
                section_type = str(section.get("type") or "section")
                title = str(section.get("title") or "").strip()
                page_label = "Homepage" if page_path == "/" else str(page_path).strip("/").replace("-", " ").title()
                context = {
                    "page": str(page_path),
                    "section_id": section_id,
                    "section_type": section_type,
                    "label": title or (
                        f"{page_label} image"
                        if section_type == "image"
                        else section_type.replace("_", " ").title()
                    ),
                    "detail": "Primary image",
                }
                props_path = ("pages", page_path, "sections", index, "props")
                props = section.get("props")
                if section_type == "image":
                    target = props if isinstance(props, dict) else {}
                    seen.add(props_path)
                    output[_placement_id("layout", props_path)] = {
                        **context,
                        "root": "layout",
                        "path": props_path,
                        "target": target,
                        "preset": media_preset(
                            target.get("preset"), context["section_type"]
                        ),
                    }
                if isinstance(props, dict):
                    _walk_media_targets(
                        props, "layout", props_path, context, output, seen
                    )

    if isinstance(hero, dict):
        if hero.get("mode", "standard") == "standard":
            context = {
                "page": "/",
                "section_id": "hero",
                "section_type": "hero",
                "label": "Homepage hero",
                "detail": "Primary image",
            }
            if hero.get("media_id") or LEGACY_IMAGE_KEYS.intersection(hero):
                path = ()
                output[_placement_id("hero", path)] = {
                    **context,
                    "root": "hero",
                    "path": path,
                    "target": hero,
                    "preset": media_preset(hero.get("preset"), "hero"),
                }
        slots = hero.get("media_slots", {})
        if isinstance(slots, dict):
            for slot_name, target in slots.items():
                if not isinstance(target, dict):
                    continue
                path = ("media_slots", slot_name)
                semantic_label = " ".join(str(target.get("label") or "").split())[:120]
                output[_placement_id("hero", path)] = {
                    "root": "hero",
                    "path": path,
                    "target": target,
                    "page": "/",
                    "section_id": "hero",
                    "section_type": "custom_hero",
                    "label": semantic_label or "Homepage custom hero",
                    "detail": str(slot_name).replace("_", " ").title(),
                    "preset": media_preset(target.get("preset"), "custom_hero"),
                }
    return output


def replace_site_media_placement(
    document,
    path,
    media_id,
    alt_mode,
    alt_text,
    *,
    preset="",
    caption="",
    focal_point=None,
):
    """Copy a composition document and update only one approved media target."""
    updated = deepcopy(document) if isinstance(document, dict) else {}
    target = updated
    for part in path:
        if isinstance(part, int):
            if not isinstance(target, list) or part >= len(target):
                raise KeyError(path)
            target = target[part]
        else:
            if not isinstance(target, dict):
                raise KeyError(path)
            if part not in target and part == "props":
                target[part] = {}
            if part not in target:
                raise KeyError(path)
            target = target[part]
    if not isinstance(target, dict):
        raise KeyError(path)

    for key in LEGACY_IMAGE_KEYS | PLACEMENT_FIELDS:
        target.pop(key, None)
    if media_id:
        target["media_id"] = media_id
    if preset:
        target["preset"] = preset
    if caption:
        target["caption"] = caption
    if focal_point:
        target["focal_point"] = {
            "x": float(focal_point["x"]),
            "y": float(focal_point["y"]),
        }
    if alt_mode == "override":
        target["alt_text"] = alt_text
    elif alt_mode == "decorative":
        target["decorative"] = True
    return updated


def media_usage(tenant, asset_id):
    """List distinct public placement locations that reference an asset."""
    target = str(asset_id)
    matches = {}
    for layout, hero in (
        (tenant.site_layout, tenant.site_hero),
        (tenant.site_draft_layout, tenant.site_draft_hero),
    ):
        for placement_id, item in site_media_placement_targets(
            layout or {}, hero or {}
        ).items():
            if str(item["target"].get("media_id") or "") == target:
                matches[placement_id] = (
                    f"{item['page']} — {item['label']} — {item['detail']}"
                )
    if tenant:
        from apps.tenants.context import tenant_context
        from apps.tenants.databases import register_tenant_database

        from .models import Page, Post
        from .resource_models import (
            GalleryItems,
            Products,
            Programs,
            SchoolNotices,
            SchoolPublications,
            Services,
        )

        alias = register_tenant_database(tenant.tenant_key)
        with tenant_context(tenant.tenant_key):
            for page in Page.objects.using(alias).filter(
                featured_media__asset_id=asset_id
            ):
                path = "/" if page.slug == "home" else f"/{page.slug}"
                matches[f"page:{page.pk}"] = f"{path} — Page featured image"
            for post in Post.objects.using(alias).filter(
                featured_media__asset_id=asset_id
            ):
                matches[f"post:{post.pk}"] = (
                    f"/news/{post.slug} — Post featured image"
                )
            for program in Programs.objects.using(alias).filter(
                featured_media__asset_id=asset_id
            ):
                matches[f"program:{program.pk}"] = (
                    f"/programs/{program.slug} — Programme featured image"
                )
            for notice in SchoolNotices.objects.using(alias).filter(
                attachments__asset_id=asset_id
            ).distinct():
                matches[f"school-notice:{notice.pk}"] = (
                    f"/notices/{notice.slug} — Notice attachment"
                )
            for publication in SchoolPublications.objects.using(alias).filter(
                file_media__asset_id=asset_id
            ):
                matches[f"school-publication:{publication.pk}"] = (
                    f"/publications/{publication.slug} — Publication download"
                )
            for item in GalleryItems.objects.using(alias).filter(
                media__asset_id=asset_id
            ):
                matches[f"gallery-item:{item.pk}"] = (
                    f"/gallery — {item.title or item.name or item.slug}"
                )
            for model, label in (
                (Services, "Service"),
                (Products, "Product"),
            ):
                for item in model.objects.using(alias).filter(
                    media__asset_id=asset_id
                ):
                    matches[f"{label.lower()}:{item.pk}"] = (
                        f"{label}: {item.title or item.name}"
                    )
    return sorted(matches.values())


def public_media_dto(media):
    metadata = media.metadata if isinstance(media.metadata, dict) else {}
    url = media.file.url
    if url.startswith("/"):
        url = urljoin(f"{settings.PUBLIC_API_URL.rstrip('/')}/", url.lstrip("/"))
    return {
        "id": str(media.asset_id),
        "url": url,
        "kind": metadata.get("kind", "document"),
        "mime_type": metadata.get("content_type", "application/octet-stream"),
        "width": metadata.get("width"),
        "height": metadata.get("height"),
        "bytes": metadata.get("size"),
        "checksum_sha256": metadata.get("checksum_sha256", ""),
        "dominant_color": metadata.get("dominant_color", ""),
        "credit": media.credit,
        "copyright_owner": media.copyright_owner,
        "rights_status": media.rights_status,
        "rights_expires_at": (
            media.rights_expires_at.isoformat() if media.rights_expires_at else None
        ),
        "title": media.title,
        "alt": media.alt_text,
    }
