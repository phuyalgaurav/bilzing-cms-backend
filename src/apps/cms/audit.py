"""Tenant-local activity logging for the shared CMS record experience."""

import json

from .models import CmsRecordActivity


def record_activity(request, resource_path, record, event, changes=None):
    """Append a safe, immutable activity event for a concrete CMS record."""

    actor = ""
    if getattr(request, "user", None) and request.user.is_authenticated:
        actor = request.user.email or ""
    normalized_changes = json.loads(json.dumps(changes or {}, default=str))
    return CmsRecordActivity.objects.create(
        resource_path=resource_path,
        record_slug=record.slug,
        event=event,
        actor_email=actor,
        changes=normalized_changes,
    )
