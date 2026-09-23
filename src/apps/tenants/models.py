import hashlib
import json
from pathlib import Path
from uuid import uuid4

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.db import models
from django.utils.text import get_valid_filename, slugify

from apps.base.models import TimeAuditModel

from .domains import normalize_hostname, runtime_url
from .experiences import default_experience, validate_experience, validate_published_experience
from .modules import PRESETS, default_enabled_modules, resolve_modules
from .presentation import (
    default_dashboard_widgets,
    default_sidebar_navigation,
    normalized_dashboard_widgets,
    normalized_sidebar_navigation,
)
from .theme import ADMIN_THEME_HELP_TEXT, default_admin_theme, normalized_admin_theme
from .storage import TenantBrandingStorage


def site_snapshot_checksum(configuration):
    """Hash a JSON configuration deterministically for history verification."""
    encoded = json.dumps(
        configuration,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()

tenant_key_validator = RegexValidator(
    regex=r"^[a-z0-9][a-z0-9-]{1,61}[a-z0-9]$",
    message="Use 3-63 lowercase letters, numbers, or internal hyphens.",
)


def tenant_branding_upload_path(instance, filename):
    """Keep control-plane branding assets in the tenant's R2 namespace."""
    stem = get_valid_filename(Path(filename).stem)[:80] or "image"
    suffix = Path(filename).suffix.lower()[:12]
    return f"tenants/{instance.tenant_key}/branding/{uuid4().hex}-{stem}{suffix}"


class TenantSite(TimeAuditModel):
    """Global control-plane record for one isolated CMS tenant."""

    name = models.CharField(max_length=150)
    tenant_key = models.CharField(
        max_length=63,
        unique=True,
        blank=True,
        validators=[tenant_key_validator],
        help_text="Internal immutable slug generated from the tenant name.",
    )
    domain = models.CharField(
        max_length=253,
        unique=True,
        blank=True,
        help_text="Optional custom public hostname. The demo hostname is automatic.",
    )
    admin_email = models.EmailField()
    module_preset = models.CharField(
        max_length=50,
        choices=tuple((key, value["label"]) for key, value in PRESETS.items()),
        default="general_business",
    )
    enabled_modules = models.JSONField(
        default=default_enabled_modules,
        blank=True,
        help_text="Resolved module keys. Required base modules are always restored.",
    )
    seed_dummy_data = models.BooleanField(
        default=True,
        help_text="Create starter pages, navigation, and preset-aware sample content.",
    )
    admin_theme = models.JSONField(
        blank=True,
        default=default_admin_theme,
        help_text=ADMIN_THEME_HELP_TEXT,
    )
    admin_logo = models.ImageField(
        upload_to=tenant_branding_upload_path,
        storage=TenantBrandingStorage(),
        blank=True,
        help_text="Upload the logo shown in the tenant CMS sidebar. Stored in R2.",
    )
    admin_favicon = models.ImageField(
        upload_to=tenant_branding_upload_path,
        storage=TenantBrandingStorage(),
        blank=True,
        help_text="Upload the favicon for the tenant CMS. Stored in R2.",
    )
    admin_login_background = models.ImageField(
        upload_to=tenant_branding_upload_path,
        storage=TenantBrandingStorage(),
        blank=True,
        help_text="Upload the tenant CMS login background. Stored in R2.",
    )
    sidebar_navigation = models.JSONField(
        blank=True,
        default=default_sidebar_navigation,
        help_text="Ordered CMS admin sidebar categories and module keys.",
    )
    dashboard_widgets = models.JSONField(
        blank=True,
        default=default_dashboard_widgets,
        help_text="Dashboard sections visible to this tenant.",
    )
    public_capabilities = models.JSONField(
        blank=True,
        default=dict,
        help_text="Tenant restrictions for safe public read and submission resources.",
    )
    role_permissions = models.JSONField(
        blank=True,
        default=dict,
        help_text="Action policies applied to this tenant's built-in staff roles.",
    )
    site_layout = models.JSONField(
        blank=True,
        default=dict,
        help_text=(
            "Public page composition for the shared consumer renderer. This only "
            "describes sections; CMS resource data remains in the tenant database."
        ),
    )
    site_seo = models.JSONField(blank=True, default=dict)
    site_footer = models.JSONField(blank=True, default=dict)
    site_hero = models.JSONField(blank=True, default=dict)
    site_theme = models.JSONField(blank=True, default=dict)
    site_draft_layout = models.JSONField(blank=True, default=dict)
    site_draft_seo = models.JSONField(blank=True, default=dict)
    site_draft_footer = models.JSONField(blank=True, default=dict)
    site_draft_hero = models.JSONField(blank=True, default=dict)
    site_draft_theme = models.JSONField(blank=True, default=dict)
    site_experience = models.JSONField(
        blank=True,
        default=default_experience,
        help_text="Published public experience identity and settings.",
    )
    site_draft_experience = models.JSONField(
        blank=True,
        default=default_experience,
        help_text="Draft public experience identity and settings.",
    )
    site_password_hash = models.CharField(max_length=255, blank=True)
    site_access_version = models.PositiveIntegerField(default=1, editable=False)
    site_access = models.CharField(
        max_length=24,
        choices=(
            ("public", "Public"),
            ("password_protected", "Password protected"),
            ("authenticated", "Authenticated"),
            ("invite_only", "Invite only"),
        ),
        default="public",
    )
    site_manifest_version = models.PositiveIntegerField(default=1, editable=False)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]

    def _generate_unique_slug(self, using):
        base = slugify(self.name)[:63].strip("-") or "site"
        if len(base) < 3:
            base = f"{base}-site"[:63]
        candidate = base
        suffix = 2
        queryset = type(self).objects.using(using).all()
        if self.pk:
            queryset = queryset.exclude(pk=self.pk)
        while queryset.filter(tenant_key=candidate).exists():
            ending = f"-{suffix}"
            candidate = f"{base[: 63 - len(ending)].rstrip('-')}{ending}"
            suffix += 1
        return candidate

    def save(self, *args, **kwargs):
        using = kwargs.get("using") or self._state.db or "default"
        if not self.tenant_key:
            self.tenant_key = self._generate_unique_slug(using)
        self.tenant_key = self.tenant_key.lower().strip()
        self.domain = normalize_hostname(self.domain)
        if not self.domain:
            self.domain = (
                f"{self.tenant_key}.demo.{settings.SHARED_FRONTEND_BASE_DOMAIN}"
            )
        selection = resolve_modules(self.module_preset, self.enabled_modules)
        self.enabled_modules = list(selection.enabled_modules)
        self.admin_theme = normalized_admin_theme(self.admin_theme)
        previous_experience = None
        if self.pk:
            previous_experience = (
                type(self).objects.using(using)
                .filter(pk=self.pk)
                .values_list("site_experience", flat=True)
                .first()
            )
        self.site_experience = validate_published_experience(
            self.site_experience, previous=previous_experience
        )
        # Platform developers may prepare and preview an unreleased experience,
        # but the published selection must always remain selectable.
        self.site_draft_experience = validate_experience(
            self.site_draft_experience, allow_unshipped=True
        )
        self.sidebar_navigation = normalized_sidebar_navigation(
            self.sidebar_navigation, self.enabled_modules
        )
        self.dashboard_widgets = normalized_dashboard_widgets(self.dashboard_widgets)
        update_fields = kwargs.get("update_fields")
        if update_fields and "enabled_modules" in update_fields:
            kwargs["update_fields"] = {*update_fields, "sidebar_navigation"}
            update_fields = kwargs["update_fields"]
        if self.pk and (not update_fields or "site_manifest_version" not in update_fields):
            self.site_manifest_version += 1
            if update_fields:
                kwargs["update_fields"] = {*update_fields, "site_manifest_version"}
        super().save(*args, **kwargs)

    @property
    def admin_hostname(self):
        return (
            self.domains.filter(kind=TenantDomain.ADMIN, is_verified=True)
            .order_by("-is_primary", "hostname")
            .values_list("hostname", flat=True)
            .first()
        )

    @property
    def admin_url(self):
        hostname = self.admin_hostname
        if not hostname:
            return None
        return runtime_url(hostname, local_port=3002)

    def has_module(self, module_key):
        return module_key in self.enabled_modules

    def __str__(self):
        return f"{self.name} ({self.tenant_key})"


class TenantSiteSnapshot(models.Model):
    """Immutable public-site configuration captured after each publish."""

    tenant = models.ForeignKey(
        TenantSite, on_delete=models.CASCADE, related_name="site_snapshots"
    )
    schema_version = models.PositiveSmallIntegerField(default=1)
    content_revision = models.PositiveIntegerField()
    configuration = models.JSONField()
    checksum = models.CharField(max_length=64, editable=False)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="published_site_snapshots",
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-content_revision",)
        constraints = (
            models.UniqueConstraint(
                fields=("tenant", "content_revision"),
                name="tenant_snapshot_revision_uniq",
            ),
        )

    def save(self, *args, **kwargs):
        using = kwargs.get("using") or self._state.db or "default"
        if self.pk and type(self).objects.using(using).filter(pk=self.pk).exists():
            raise ValidationError("Published site snapshots are immutable.")
        if not isinstance(self.configuration, dict):
            raise ValidationError("A site snapshot configuration must be a JSON object.")
        try:
            self.checksum = site_snapshot_checksum(self.configuration)
        except (TypeError, ValueError) as exc:
            raise ValidationError("A site snapshot configuration must be JSON serializable.") from exc
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Published site snapshots cannot be deleted directly.")


class DeploymentLog(TimeAuditModel):
    """Global audit trail for provisioning and deployment activity."""

    tenant = models.ForeignKey(
        TenantSite, on_delete=models.CASCADE, related_name="deployment_logs"
    )
    status = models.CharField(max_length=30)
    message = models.TextField(blank=True)
    external_id = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["-created_at"]


class TenantDomain(TimeAuditModel):
    """One verified hostname mapped to a tenant's shared runtime frontend."""

    DEMO = "demo"
    CUSTOM = "custom"
    ADMIN = "admin"
    KIND_CHOICES = (
        (DEMO, "Demo"),
        (CUSTOM, "Custom"),
        (ADMIN, "Admin"),
    )

    tenant = models.ForeignKey(
        TenantSite, related_name="domains", on_delete=models.CASCADE
    )
    hostname = models.CharField(max_length=253, unique=True, db_index=True)
    kind = models.CharField(max_length=20, choices=KIND_CHOICES)
    is_primary = models.BooleanField(default=False)
    is_verified = models.BooleanField(default=False)

    class Meta:
        ordering = ("tenant__name", "kind", "hostname")
        constraints = (
            models.UniqueConstraint(
                fields=("tenant", "kind"),
                condition=models.Q(is_primary=True),
                name="tenant_one_primary_domain_per_kind",
            ),
        )

    def save(self, *args, **kwargs):
        self.hostname = normalize_hostname(self.hostname)
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.hostname} → {self.tenant.tenant_key}"
