from pathlib import Path
from uuid import uuid4

from django.core.validators import RegexValidator
from django.db import models
from django.utils.text import get_valid_filename

from apps.base.models import TimeAuditModel

from .modules import PRESETS, default_enabled_modules, resolve_modules
from .presentation import (
    default_dashboard_widgets,
    default_sidebar_navigation,
    normalized_dashboard_widgets,
    normalized_sidebar_navigation,
)
from .theme import ADMIN_THEME_HELP_TEXT, default_admin_theme, normalized_admin_theme
from .storage import TenantBrandingStorage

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
        max_length=63, unique=True, validators=[tenant_key_validator]
    )
    domain = models.CharField(max_length=253, unique=True)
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
    provision_admin_frontend = models.BooleanField(
        default=True,
        help_text=(
            "Deploy a configured instance of the canonical admin frontend while "
            "provisioning this tenant."
        ),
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
    admin_frontend_url = models.URLField(blank=True)
    admin_deployment_provider = models.CharField(
        max_length=20,
        blank=True,
        choices=(("local", "Local development"), ("vercel", "Vercel")),
    )
    admin_deployment_domain = models.CharField(max_length=253, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]

    def save(self, *args, **kwargs):
        self.tenant_key = self.tenant_key.lower().strip()
        self.domain = self.domain.lower().strip().rstrip(".")
        selection = resolve_modules(self.module_preset, self.enabled_modules)
        self.enabled_modules = list(selection.enabled_modules)
        self.admin_theme = normalized_admin_theme(self.admin_theme)
        self.sidebar_navigation = normalized_sidebar_navigation(
            self.sidebar_navigation, self.enabled_modules
        )
        self.dashboard_widgets = normalized_dashboard_widgets(self.dashboard_widgets)
        update_fields = kwargs.get("update_fields")
        if update_fields and "enabled_modules" in update_fields:
            kwargs["update_fields"] = {*update_fields, "sidebar_navigation"}
        super().save(*args, **kwargs)

    @property
    def has_deployment(self):
        return bool(self.admin_frontend_url)

    def has_module(self, module_key):
        return module_key in self.enabled_modules

    def __str__(self):
        return f"{self.name} ({self.tenant_key})"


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
