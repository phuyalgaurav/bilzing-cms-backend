import json
import re

from django import forms
from django.contrib import admin
from django.core.exceptions import ValidationError
from django.core.validators import URLValidator
from django.db import models
from django_json_widget.widgets import JSONEditorWidget

from .models import DeploymentLog, TenantSite
from .modules import BASE_MODULES, MODULE_CATALOG, PRESETS, resolve_modules
from .theme import default_admin_theme, normalized_admin_theme

COLOR_PATTERN = re.compile(
    r"^(#[0-9a-f]{3,8}|rgba?\([\d\s,.%]+\))$", re.IGNORECASE
)
RADIUS_PATTERN = re.compile(r"^[\d.]+(px|rem|em)$")
THEME_COLOR_KEYS = (
    "primary_color",
    "secondary_color",
    "accent_color",
    "background_color",
    "surface_color",
    "text_color",
    "muted_text_color",
)
THEME_URL_KEYS = (
    "logo_url",
    "favicon_url",
    "login_background_url",
    "support_url",
)


class TenantSiteAdminForm(forms.ModelForm):
    enabled_modules = forms.MultipleChoiceField(
        choices=tuple((key, value[0]) for key, value in MODULE_CATALOG.items()),
        widget=forms.CheckboxSelectMultiple,
        required=False,
        help_text="Base modules are mandatory and will be restored automatically.",
    )

    class Meta:
        model = TenantSite
        fields = "__all__"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["module_preset"].widget.attrs.update(
            {
                "data-base-modules": json.dumps(BASE_MODULES),
                "data-module-presets": json.dumps(
                    {key: list(value["modules"]) for key, value in PRESETS.items()}
                ),
            }
        )
        if self.instance and self.instance.pk:
            self.initial["enabled_modules"] = self.instance.enabled_modules
            self.initial["admin_theme"] = normalized_admin_theme(
                self.instance.admin_theme
            )
        elif not self.is_bound:
            self.initial["enabled_modules"] = resolve_modules(
                "general_business"
            ).enabled_modules
            self.initial["admin_theme"] = default_admin_theme()

    def clean_enabled_modules(self):
        preset = self.cleaned_data.get("module_preset", "general_business")
        return list(
            resolve_modules(
                preset, self.cleaned_data["enabled_modules"]
            ).enabled_modules
        )

    def clean_admin_theme(self):
        theme = self.cleaned_data.get("admin_theme")
        if not isinstance(theme, dict):
            raise ValidationError("Admin theme must be a JSON object.")
        theme = normalized_admin_theme(theme)
        errors = []
        for key in THEME_COLOR_KEYS:
            if not isinstance(theme[key], str) or not COLOR_PATTERN.fullmatch(
                theme[key]
            ):
                errors.append(f"{key} must be a hex, rgb(), or rgba() color.")
        if not RADIUS_PATTERN.fullmatch(str(theme["border_radius"])):
            errors.append("border_radius must use px, rem, or em, such as 0.75rem.")
        if theme["sidebar_position"] not in {"left", "right"}:
            errors.append("sidebar_position must be left or right.")
        if theme["sidebar_style"] not in {"solid", "soft"}:
            errors.append("sidebar_style must be solid or soft.")
        validate_url = URLValidator(schemes=("http", "https"))
        for key in THEME_URL_KEYS:
            value = theme[key]
            if value:
                try:
                    validate_url(value)
                except ValidationError:
                    errors.append(f"{key} must be empty or a valid HTTP(S) URL.")
        if errors:
            raise ValidationError(errors)
        return theme

    class Media:
        js = ("tenants/admin/tenant_modules.js",)


@admin.register(TenantSite)
class TenantSiteAdmin(admin.ModelAdmin):
    form = TenantSiteAdminForm
    list_display = (
        "name",
        "tenant_key",
        "domain",
        "admin_email",
        "module_preset",
        "provision_admin_frontend",
        "admin_deployment_provider",
        "is_active",
    )
    list_filter = (
        "module_preset",
        "is_active",
        "provision_admin_frontend",
        "admin_deployment_provider",
    )
    search_fields = ("name", "tenant_key", "domain", "admin_email")
    readonly_fields = (
        "admin_frontend_url",
        "admin_deployment_provider",
        "created_at",
        "updated_at",
    )
    formfield_overrides = {
        models.JSONField: {"widget": JSONEditorWidget},
    }
    fieldsets = (
        (
            "Tenant",
            {
                "fields": (
                    "name",
                    "tenant_key",
                    "domain",
                    "admin_email",
                    "module_preset",
                    "enabled_modules",
                    "seed_dummy_data",
                    "is_active",
                )
            },
        ),
        (
            "Admin frontend",
            {
                "fields": (
                    "provision_admin_frontend",
                    "admin_theme",
                    "admin_frontend_url",
                    "admin_deployment_provider",
                ),
                "description": (
                    "Every tenant uses the same canonical admin-frontend repository. "
                    "This configuration changes its branding and presentation."
                ),
            },
        ),
        ("Audit", {"fields": ("created_at", "updated_at")}),
    )


@admin.register(DeploymentLog)
class DeploymentLogAdmin(admin.ModelAdmin):
    list_display = ("tenant", "status", "created_at")
    list_filter = ("status",)
    readonly_fields = (
        "tenant",
        "status",
        "message",
        "external_id",
        "created_at",
        "updated_at",
    )
