import uuid

from django.db import models

from apps.base.models import TimeAuditModel


class TenantModel(TimeAuditModel):
    """Base for models whose tables exist only in tenant databases."""

    class Meta:
        abstract = True


class TenantRole(TenantModel):
    SUPER_ADMIN = "super_admin"
    ADMINISTRATOR = "administrator"
    MANAGER = "manager"
    EDITOR = "editor"
    SALES = "sales"
    ACCOUNTANT = "accountant"
    SUPPORT = "support"
    STAFF = "staff"
    VIEWER = "viewer"
    ROLE_CHOICES = [
        (SUPER_ADMIN, "Super Admin"),
        (ADMINISTRATOR, "Administrator"),
        (MANAGER, "Manager"),
        (EDITOR, "Editor"),
        (SALES, "Sales"),
        (ACCOUNTANT, "Accountant"),
        (SUPPORT, "Support"),
        (STAFF, "Staff"),
        (VIEWER, "Viewer"),
    ]

    name = models.CharField(max_length=32, choices=ROLE_CHOICES, unique=True)
    permissions = models.JSONField(default=list)

    def __str__(self):
        return self.get_name_display()


class TenantMember(TenantModel):
    email = models.EmailField(unique=True)
    role = models.CharField(
        max_length=32, choices=TenantRole.ROLE_CHOICES, default=TenantRole.VIEWER
    )
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.email} ({self.get_role_display()})"


class PublishableTenantModel(TenantModel):
    STATUS_DRAFT = "draft"
    STATUS_PUBLISHED = "published"
    STATUS_CHOICES = [(STATUS_DRAFT, "Draft"), (STATUS_PUBLISHED, "Published")]

    title = models.CharField(max_length=255)
    slug = models.SlugField(max_length=220, unique=True)
    status = models.CharField(
        max_length=20, choices=STATUS_CHOICES, default=STATUS_DRAFT
    )
    published_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        abstract = True
        ordering = ["-created_at"]


class Page(PublishableTenantModel):
    excerpt = models.TextField(blank=True)
    featured_image = models.URLField(blank=True)
    featured_media = models.ForeignKey(
        "MediaBlock",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="featured_pages",
    )
    content = models.JSONField(default=dict, blank=True)
    seo = models.JSONField(default=dict, blank=True)

    def __str__(self):
        return self.title


class Post(PublishableTenantModel):
    excerpt = models.TextField(blank=True)
    content = models.JSONField(default=dict, blank=True)
    author_name = models.CharField(max_length=150, blank=True)
    featured_image = models.URLField(blank=True)
    featured_media = models.ForeignKey(
        "MediaBlock",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="featured_posts",
    )
    tags = models.JSONField(default=list, blank=True)
    notice_category = models.CharField(max_length=64, blank=True)
    notice_locale = models.CharField(max_length=12, default="en", blank=True)
    notice_pinned = models.BooleanField(default=False)
    notice_expires_at = models.DateField(null=True, blank=True)

    def __str__(self):
        return self.title


class Navigation(TenantModel):
    name = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(max_length=100, unique=True)
    items = models.JSONField(default=list, blank=True)

    def __str__(self):
        return self.name


class MediaBlock(TenantModel):
    STATUS_ACTIVE = "active"
    STATUS_ARCHIVED = "archived"
    STATUS_CHOICES = ((STATUS_ACTIVE, "Active"), (STATUS_ARCHIVED, "Archived"))
    RIGHTS_UNKNOWN = "unknown"
    RIGHTS_CLEARED = "cleared"
    RIGHTS_RESTRICTED = "restricted"
    RIGHTS_EXPIRED = "expired"
    RIGHTS_STATUS_CHOICES = (
        (RIGHTS_UNKNOWN, "Unknown"),
        (RIGHTS_CLEARED, "Cleared"),
        (RIGHTS_RESTRICTED, "Restricted"),
        (RIGHTS_EXPIRED, "Expired"),
    )

    asset_id = models.UUIDField(default=uuid.uuid4, editable=False, unique=True)
    title = models.CharField(max_length=255, blank=True)
    file = models.FileField(upload_to="media/%Y/%m/")
    alt_text = models.CharField(max_length=255, blank=True)
    source_url = models.URLField(blank=True)
    credit = models.CharField(max_length=255, blank=True)
    copyright_owner = models.CharField(max_length=255, blank=True)
    rights_status = models.CharField(
        max_length=16, choices=RIGHTS_STATUS_CHOICES, default=RIGHTS_UNKNOWN
    )
    rights_expires_at = models.DateField(null=True, blank=True)
    rights_notes = models.TextField(blank=True)
    status = models.CharField(
        max_length=16, choices=STATUS_CHOICES, default=STATUS_ACTIVE
    )
    metadata = models.JSONField(default=dict, blank=True)

    def __str__(self):
        return self.title or self.file.name


class ResourceTenantModel(TenantModel):
    """Shared publishing lifecycle for concrete optional-module models."""

    STATUS_DRAFT = "draft"
    STATUS_PUBLISHED = "published"
    STATUS_ARCHIVED = "archived"
    STATUS_CHOICES = [
        (STATUS_DRAFT, "Draft"),
        (STATUS_PUBLISHED, "Published"),
        (STATUS_ARCHIVED, "Archived"),
    ]
    VISIBILITY_PUBLIC = "public"
    VISIBILITY_PRIVATE = "private"
    VISIBILITY_CHOICES = [
        (VISIBILITY_PUBLIC, "Public"),
        (VISIBILITY_PRIVATE, "Private"),
    ]

    title = models.CharField(max_length=255, blank=True)
    slug = models.SlugField(max_length=220, unique=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_DRAFT)
    visibility = models.CharField(max_length=20, choices=VISIBILITY_CHOICES, default=VISIBILITY_PRIVATE)
    published_at = models.DateTimeField(null=True, blank=True)
    sort_order = models.IntegerField(default=0)

    class Meta:
        abstract = True
        ordering = ["sort_order", "-created_at"]

    def __str__(self):
        return self.title or self.slug


class CmsTag(TenantModel):
    """Tenant-owned labels that can be attached to any CMS record."""

    name = models.CharField(max_length=80, unique=True)
    slug = models.SlugField(max_length=96, unique=True)
    color = models.CharField(max_length=16, blank=True)

    class Meta:
        ordering = ("name",)

    def __str__(self):
        return self.name


class CmsRecordTag(TenantModel):
    """A tag assignment addressed by canonical resource path and record slug."""

    resource_path = models.CharField(max_length=128, db_index=True)
    record_slug = models.SlugField(max_length=220, db_index=True)
    tag = models.ForeignKey(CmsTag, on_delete=models.CASCADE, related_name="assignments")

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("resource_path", "record_slug", "tag"),
                name="cms_unique_record_tag",
            )
        ]
        indexes = [
            models.Index(fields=("resource_path", "record_slug"), name="cms_record_tag_lookup"),
        ]


class CmsRecordNote(TenantModel):
    """Internal staff note for a concrete CMS resource record."""

    resource_path = models.CharField(max_length=128, db_index=True)
    record_slug = models.SlugField(max_length=220, db_index=True)
    body = models.TextField()
    author_email = models.EmailField(blank=True)
    assigned_to = models.EmailField(blank=True)

    class Meta:
        ordering = ("-created_at",)
        indexes = [
            models.Index(fields=("resource_path", "record_slug", "-created_at"), name="cms_record_note_lookup"),
        ]


class CmsRecordAttachment(TenantModel):
    """A staff attachment retained alongside any concrete CMS resource record."""

    resource_path = models.CharField(max_length=128, db_index=True)
    record_slug = models.SlugField(max_length=220, db_index=True)
    title = models.CharField(max_length=255, blank=True)
    file = models.FileField(upload_to="record-attachments/%Y/%m/")
    metadata = models.JSONField(default=dict, blank=True)
    uploaded_by_email = models.EmailField(blank=True)

    class Meta:
        ordering = ("-created_at",)
        indexes = [
            models.Index(fields=("resource_path", "record_slug", "-created_at"), name="cms_record_attachment_lookup"),
        ]


class CmsRecordActivity(TenantModel):
    """Immutable event log for admin work performed on tenant CMS records."""

    resource_path = models.CharField(max_length=128, db_index=True)
    record_slug = models.SlugField(max_length=220, db_index=True)
    event = models.CharField(max_length=64)
    actor_email = models.EmailField(blank=True)
    changes = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ("-created_at",)
        indexes = [
            models.Index(fields=("resource_path", "record_slug", "-created_at"), name="cms_record_activity_lookup"),
        ]


class CmsWorkflowLink(TenantModel):
    """Explicit cross-module link where a direct foreign key is unavailable."""

    source_path = models.CharField(max_length=128, db_index=True)
    source_slug = models.SlugField(max_length=220, db_index=True)
    target_path = models.CharField(max_length=128, db_index=True)
    target_slug = models.SlugField(max_length=220, db_index=True)
    relation = models.CharField(max_length=64)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("source_path", "source_slug", "target_path", "target_slug", "relation"),
                name="cms_unique_workflow_link",
            )
        ]
        indexes = [
            models.Index(fields=("source_path", "source_slug"), name="cms_workflow_source_lookup"),
            models.Index(fields=("target_path", "target_slug"), name="cms_workflow_target_lookup"),
        ]


# Importing this registry registers each concrete optional-module model with
# Django's app registry.
from .resource_models import RESOURCE_MODELS  # noqa: E402,F401
