from django.db import models

from apps.base.models import TimeAuditModel


class TenantModel(TimeAuditModel):
    """Base for models whose tables exist only in tenant databases."""

    class Meta:
        abstract = True


class TenantRole(TenantModel):
    SUPER_ADMIN = "super_admin"
    EDITOR = "editor"
    VIEWER = "viewer"
    ROLE_CHOICES = [
        (SUPER_ADMIN, "Super Admin"),
        (EDITOR, "Editor"),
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
    content = models.JSONField(default=dict, blank=True)
    seo = models.JSONField(default=dict, blank=True)

    def __str__(self):
        return self.title


class Post(PublishableTenantModel):
    excerpt = models.TextField(blank=True)
    content = models.JSONField(default=dict, blank=True)
    author_name = models.CharField(max_length=150, blank=True)
    featured_image = models.URLField(blank=True)
    tags = models.JSONField(default=list, blank=True)

    def __str__(self):
        return self.title


class Navigation(TenantModel):
    name = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(max_length=100, unique=True)
    items = models.JSONField(default=list, blank=True)

    def __str__(self):
        return self.name


class MediaBlock(TenantModel):
    title = models.CharField(max_length=255, blank=True)
    file = models.FileField(upload_to="media/%Y/%m/")
    alt_text = models.CharField(max_length=255, blank=True)
    metadata = models.JSONField(default=dict, blank=True)

    def __str__(self):
        return self.title or self.file.name


class ModuleRecord(TenantModel):
    """Schema-flexible record for an enabled tenant module resource."""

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

    module_key = models.CharField(max_length=64, db_index=True)
    resource_type = models.CharField(max_length=64, db_index=True)
    title = models.CharField(max_length=255, blank=True)
    slug = models.SlugField(max_length=220)
    status = models.CharField(
        max_length=20, choices=STATUS_CHOICES, default=STATUS_DRAFT, db_index=True
    )
    visibility = models.CharField(
        max_length=20,
        choices=VISIBILITY_CHOICES,
        default=VISIBILITY_PRIVATE,
        db_index=True,
    )
    published_at = models.DateTimeField(null=True, blank=True)
    sort_order = models.IntegerField(default=0)
    data = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["sort_order", "-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=("module_key", "resource_type", "slug"),
                name="cms_unique_module_resource_slug",
            )
        ]
        indexes = [
            models.Index(
                fields=("module_key", "resource_type", "status", "visibility"),
                name="cms_module_public_idx",
            )
        ]

    def __str__(self):
        return self.title or self.slug
