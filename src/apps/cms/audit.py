"""Tenant-local activity logging for the shared CMS record experience."""

import json

from django.db.models import Q

from .models import (
    CmsRecordActivity,
    CmsRecordAttachment,
    CmsRecordNote,
    CmsRecordTag,
    CmsWorkflowLink,
)


def record_activity(request, resource_path, record, event, changes=None):
    """Append a safe, immutable activity event for a concrete CMS record."""

    actor = ""
    if getattr(request, "user", None) and request.user.is_authenticated:
        actor = request.user.email or ""
    normalized_changes = json.loads(json.dumps(changes or {}, default=str))
    record_identifier = (
        getattr(record, "slug", "")
        or getattr(record, "email", "")
        or getattr(record, "name", "")
        or record.pk
    )
    return CmsRecordActivity.objects.create(
        resource_path=resource_path,
        record_slug=str(record_identifier),
        event=event,
        actor_email=actor,
        changes=normalized_changes,
    )


def move_record_context(resource_path, old_slug, new_slug):
    """Keep generic staff context attached when a resource slug changes."""
    if not old_slug or old_slug == new_slug:
        return
    lookup = {"resource_path": resource_path, "record_slug": old_slug}
    for model in (
        CmsRecordTag,
        CmsRecordNote,
        CmsRecordAttachment,
        CmsRecordActivity,
    ):
        model.objects.filter(**lookup).update(record_slug=new_slug)
    CmsWorkflowLink.objects.filter(
        source_path=resource_path, source_slug=old_slug
    ).update(source_slug=new_slug)
    CmsWorkflowLink.objects.filter(
        target_path=resource_path, target_slug=old_slug
    ).update(target_slug=new_slug)


def delete_record_context(resource_path, record_slug):
    """Delete mutable record context while preserving its immutable activity log."""
    lookup = {"resource_path": resource_path, "record_slug": record_slug}
    attachments = list(CmsRecordAttachment.objects.filter(**lookup))
    CmsRecordTag.objects.filter(**lookup).delete()
    CmsRecordNote.objects.filter(**lookup).delete()
    CmsRecordAttachment.objects.filter(**lookup).delete()
    CmsWorkflowLink.objects.filter(
        Q(source_path=resource_path, source_slug=record_slug)
        | Q(target_path=resource_path, target_slug=record_slug)
    ).delete()
    for attachment in attachments:
        if attachment.file:
            attachment.file.delete(save=False)
