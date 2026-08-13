import json
import re
from typing import ClassVar

from django import forms
from django.contrib import admin, messages
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.validators import URLValidator
from django.db import models, transaction
from django.http import HttpResponseRedirect
from django.template.response import TemplateResponse
from django.urls import path, reverse
from django_json_widget.widgets import JSONEditorWidget

from apps.cms.module_api import MODULE_APIS

from .context import tenant_context
from .databases import register_tenant_database, tenant_database_path
from .middleware import ADMIN_TENANT_SESSION_KEY
from .models import DeploymentLog, TenantSite
from .modules import BASE_MODULES, MODULE_CATALOG, PRESETS, resolve_modules
from .presentation import (
    DASHBOARD_WIDGET_CHOICES,
    default_dashboard_widgets,
    default_sidebar_navigation,
    normalized_sidebar_navigation,
)
from .services.tenant_cleanup import delete_tenant_resources
from .theme import default_admin_theme, normalized_admin_theme

COLOR_PATTERN = re.compile(r"^(#[0-9a-f]{3,8}|rgba?\([\d\s,.%]+\))$", re.IGNORECASE)
RADIUS_PATTERN = re.compile(r"^[\d.]+(px|rem|em)$")
THEME_COLOR_KEYS = (
    "primary_color",
    "secondary_color",
    "accent_color",
    "background_color",
    "surface_color",
    "text_color",
    "muted_text_color",
    "border_color",
    "brand_contrast_color",
    "danger_color",
)
THEME_URL_KEYS = (
    "support_url",
)
User = get_user_model()


def theme_color_field(label):
    return forms.RegexField(
        regex=COLOR_PATTERN,
        required=False,
        widget=forms.TextInput(attrs={"type": "color"}),
        label=label,
        error_messages={"invalid": "Enter a valid hex, rgb(), or rgba() color."},
    )


class TenantSiteAdminForm(forms.ModelForm):
    admin_theme = forms.JSONField(
        required=False,
        label="Theme JSON",
        help_text=(
            "The persisted tenant-admin theme object. Visual controls above edit "
            "this JSON; edit it directly for supported extensions."
        ),
        widget=JSONEditorWidget(height="360px"),
    )
    admin_password = forms.CharField(
        required=False,
        strip=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
        label="Initial admin password",
        help_text=(
            "Required when the admin email does not already have a CMS login. "
            "Existing users keep their current password."
        ),
    )
    confirm_admin_password = forms.CharField(
        required=False,
        strip=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
        label="Confirm admin password",
    )
    brand_name = forms.CharField(required=False, label="Admin product name")
    support_url = forms.URLField(required=False, label="Help and support URL")
    primary_color = theme_color_field("Primary color")
    secondary_color = theme_color_field("Secondary color")
    accent_color = theme_color_field("Accent color")
    background_color = theme_color_field("Page background")
    surface_color = theme_color_field("Card and sidebar surface")
    text_color = theme_color_field("Primary text")
    muted_text_color = theme_color_field("Muted text")
    border_color = theme_color_field("Borders")
    brand_contrast_color = theme_color_field("Text on primary color")
    danger_color = theme_color_field("Destructive actions")
    font_family = forms.CharField(required=False, label="Body font stack")
    heading_font_family = forms.CharField(required=False, label="Heading font stack")
    border_radius = forms.RegexField(regex=RADIUS_PATTERN, required=False, label="Corner radius", help_text="CSS length such as 8px or 0.75rem.", error_messages={"invalid": "Use px, rem, or em, such as 0.75rem."})
    sidebar_position = forms.ChoiceField(required=False, choices=(("left", "Left"), ("right", "Right")), label="Sidebar position")
    sidebar_style = forms.ChoiceField(required=False, choices=(("solid", "Solid"), ("soft", "Soft")), label="Sidebar style")
    content_width = forms.ChoiceField(required=False, choices=(("standard", "Standard"), ("wide", "Wide"), ("full", "Full width")), label="Content width")
    density = forms.ChoiceField(required=False, choices=(("compact", "Compact"), ("comfortable", "Comfortable"), ("spacious", "Spacious")), label="Interface density")
    show_workspace_name = forms.BooleanField(required=False, label="Show workspace name")
    show_breadcrumbs = forms.BooleanField(required=False, label="Show breadcrumbs")
    show_sidebar_search = forms.BooleanField(required=False, label="Show sidebar search")
    default_sidebar_collapsed = forms.BooleanField(required=False, label="Collapse sidebar by default")
    login_message = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 2}), label="Login page message")
    enabled_modules = forms.MultipleChoiceField(
        choices=tuple((key, value[0]) for key, value in MODULE_CATALOG.items()),
        widget=forms.CheckboxSelectMultiple,
        required=False,
        help_text="Base modules are mandatory and will be restored automatically.",
    )
    sidebar_navigation = forms.CharField(
        required=False,
        label="Sidebar categories and item order",
        widget=forms.Textarea(
            attrs={
                "rows": 10,
                "class": "vLargeTextField tenant-sidebar-source",
                "data-module-labels": json.dumps(
                    {key: value[0] for key, value in MODULE_CATALOG.items()}
                    | {"settings": "Settings"}
                ),
                "data-default-navigation": json.dumps(default_sidebar_navigation()),
            }
        ),
        help_text=(
            "Arrange the tenant sidebar visually. Newly enabled tools are placed "
            "in their standard category automatically, and Settings always "
            "remains reachable."
        ),
    )
    dashboard_widgets = forms.MultipleChoiceField(
        choices=DASHBOARD_WIDGET_CHOICES,
        widget=forms.CheckboxSelectMultiple,
        required=False,
        label="Dashboard sections",
        help_text="Choose which shared dashboard sections tenant users see.",
    )
    public_read_resources = forms.MultipleChoiceField(
        required=False,
        widget=forms.CheckboxSelectMultiple,
        label="Public website content",
        help_text="Choose exactly which platform-safe resources anonymous visitors may read.",
    )
    public_create_resources = forms.MultipleChoiceField(
        required=False,
        widget=forms.CheckboxSelectMultiple,
        label="Public website submissions",
        help_text="Choose exactly which validated resources the public website may submit to.",
    )

    class Meta:
        model = TenantSite
        fields = "__all__"
        exclude = ("role_permissions",)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        public_read_choices = []
        public_create_choices = []
        for module_key, contract in MODULE_APIS.items():
            module_label = MODULE_CATALOG[module_key][0]
            public_read_choices.extend(
                (f"{module_key}/{resource}", f"{module_label} — {resource.replace('-', ' ').title()}")
                for resource in contract.public_read
            )
            public_create_choices.extend(
                (f"{module_key}/{resource}", f"{module_label} — {resource.replace('-', ' ').title()}")
                for resource in contract.public_create
            )
        self.fields["public_read_resources"].choices = public_read_choices
        self.fields["public_create_resources"].choices = public_create_choices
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
            self.initial["sidebar_navigation"] = self._format_sidebar_navigation(
                self.instance.sidebar_navigation, self.instance.enabled_modules
            )
            self.initial["dashboard_widgets"] = self.instance.dashboard_widgets
            self._set_public_capability_initial(self.instance.public_capabilities)
        elif not self.is_bound:
            self.initial["enabled_modules"] = resolve_modules(
                "general_business"
            ).enabled_modules
            self.initial["admin_theme"] = default_admin_theme()
            self.initial["sidebar_navigation"] = self._format_sidebar_navigation(
                default_sidebar_navigation(), self.initial["enabled_modules"]
            )
            self.initial["dashboard_widgets"] = default_dashboard_widgets()
            self._set_public_capability_initial({})
        theme = normalized_admin_theme(
            self.initial.get("admin_theme") or getattr(self.instance, "admin_theme", None)
        )
        for key in default_admin_theme():
            if key in self.fields:
                self.initial[key] = theme[key]

    def _set_public_capability_initial(self, overrides):
        read = []
        create = []
        for module_key, contract in MODULE_APIS.items():
            module = overrides.get(module_key, {}) if isinstance(overrides, dict) else {}
            selected_read = module.get("read", contract.public_read)
            selected_create = module.get("create", contract.public_create)
            read.extend(f"{module_key}/{resource}" for resource in selected_read)
            create.extend(f"{module_key}/{resource}" for resource in selected_create)
        self.initial["public_read_resources"] = read
        self.initial["public_create_resources"] = create

    @staticmethod
    def _format_sidebar_navigation(value, enabled_modules=None):
        return "\n".join(
            f"{category['label']}: {', '.join(category['items'])}"
            for category in normalized_sidebar_navigation(value, enabled_modules)
        )

    def clean_sidebar_navigation(self):
        value = self.cleaned_data.get("sidebar_navigation", "").strip()
        if not value:
            return default_sidebar_navigation()
        categories = []
        seen_labels = set()
        seen_items = set()
        allowed_items = set(MODULE_CATALOG) | {"settings"}
        for line_number, raw_line in enumerate(value.splitlines(), start=1):
            line = raw_line.strip()
            if not line:
                continue
            if ":" not in line:
                raise ValidationError(
                    f"Line {line_number} must use Category: item, item."
                )
            label, raw_items = line.split(":", 1)
            label = label.strip()
            label_key = label.casefold()
            if not label:
                raise ValidationError(f"Line {line_number} needs a category name.")
            if label_key in seen_labels:
                raise ValidationError(f"Category {label!r} is listed more than once.")
            items = [item.strip() for item in raw_items.split(",") if item.strip()]
            if not items:
                raise ValidationError(f"Category {label!r} needs at least one item.")
            unknown = [item for item in items if item not in allowed_items]
            if unknown:
                raise ValidationError(
                    f"Unknown sidebar item(s) on line {line_number}: "
                    f"{', '.join(unknown)}."
                )
            duplicates = [item for item in items if item in seen_items]
            if duplicates:
                raise ValidationError(
                    f"Sidebar item(s) listed more than once: {', '.join(duplicates)}."
                )
            categories.append({"label": label, "items": items})
            seen_labels.add(label_key)
            seen_items.update(items)
        return categories

    def clean_enabled_modules(self):
        preset = self.cleaned_data.get("module_preset", "general_business")
        return list(
            resolve_modules(
                preset, self.cleaned_data["enabled_modules"]
            ).enabled_modules
        )

    def clean_admin_theme(self):
        theme = self.cleaned_data.get("admin_theme")
        if theme is None:
            theme = (
                self.instance.admin_theme
                if self.instance and self.instance.pk
                else default_admin_theme()
            )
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
        if theme["content_width"] not in {"standard", "wide", "full"}:
            errors.append("content_width must be standard, wide, or full.")
        if theme["density"] not in {"compact", "comfortable", "spacious"}:
            errors.append("density must be compact, comfortable, or spacious.")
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

    def clean(self):
        cleaned_data = super().clean()
        theme = cleaned_data.get("admin_theme")
        if isinstance(theme, dict):
            structured_keys = tuple(default_admin_theme())
            stored_theme = (
                normalized_admin_theme(self.instance.admin_theme)
                if self.instance and self.instance.pk
                else default_admin_theme()
            )
            # The JSON widget is authoritative whenever its submitted value
            # differs from the persisted theme. This comparison is deliberately
            # server-side: django-json-widget updates a hidden textarea without
            # dispatching a reliable DOM change event. If JSON is unchanged,
            # merge the convenient structured controls into it.
            if theme == stored_theme and any(
                key in self.data for key in structured_keys
            ):
                for key in structured_keys:
                    if key in cleaned_data:
                        theme[key] = cleaned_data[key]
            cleaned_data["admin_theme"] = theme
        navigation = cleaned_data.get("sidebar_navigation")
        enabled_modules = cleaned_data.get("enabled_modules")
        if isinstance(navigation, list) and enabled_modules is not None:
            cleaned_data["sidebar_navigation"] = normalized_sidebar_navigation(
                navigation, enabled_modules
            )
        enabled = set(enabled_modules or [])
        capability_fields_present = (
            "public_read_resources" in self.data
            or "public_create_resources" in self.data
        )
        public_read = set(cleaned_data.get("public_read_resources") or [])
        public_create = set(cleaned_data.get("public_create_resources") or [])
        if not capability_fields_present:
            public_read = {
                f"{module_key}/{resource}"
                for module_key, contract in MODULE_APIS.items()
                for resource in contract.public_read
            }
            public_create = {
                f"{module_key}/{resource}"
                for module_key, contract in MODULE_APIS.items()
                for resource in contract.public_create
            }
        cleaned_data["public_capabilities"] = {
            module_key: {
                "read": [
                    resource for resource in contract.public_read
                    if module_key in enabled and f"{module_key}/{resource}" in public_read
                ],
                "create": [
                    resource for resource in contract.public_create
                    if module_key in enabled and f"{module_key}/{resource}" in public_create
                ],
            }
            for module_key, contract in MODULE_APIS.items()
            if module_key in enabled and (contract.public_read or contract.public_create)
        }
        email = cleaned_data.get("admin_email", "").lower().strip()
        password = cleaned_data.get("admin_password", "")
        confirmation = cleaned_data.get("confirm_admin_password", "")
        existing_user = (
            User.objects.using("default").filter(email__iexact=email).first()
        )
        if not existing_user and not password:
            self.add_error(
                "admin_password",
                "Create an initial password for this tenant administrator.",
            )
        if password != confirmation:
            self.add_error("confirm_admin_password", "The passwords do not match.")
        if existing_user and password:
            self.add_error(
                "admin_password",
                "This email already has a CMS login. Leave the password blank; "
                "the existing credentials will be reused.",
            )
        if password and not existing_user:
            try:
                validate_password(password, user=User(email=email))
            except ValidationError as exc:
                self.add_error("admin_password", exc)
        return cleaned_data

    class Media:
        # These form-specific assets are intentionally versioned. Production static files
        # are cached aggressively, so a new visual control must not reuse an old URL.
        css: ClassVar = {
            "all": ("/static/tenants/admin/tenant_control.css?v=20260812-visual2",)
        }
        js: ClassVar = (
            "/static/tenants/admin/tenant_modules.js?v=20260812-visual2",
            "/static/tenants/admin/tenant_control.js?v=20260813-theme-runtime",
        )


@admin.register(TenantSite)
class TenantSiteAdmin(admin.ModelAdmin):
    form = TenantSiteAdminForm
    change_form_template = "admin/tenants/tenantsite/change_form.html"
    list_display = (
        "name",
        "tenant_key",
        "domain",
        "admin_email",
        "module_preset",
        "provision_admin_frontend",
        "deployment_status",
        "admin_deployment_provider",
        "admin_deployment_domain",
        "is_active",
    )
    list_filter = (
        "module_preset",
        "is_active",
        "provision_admin_frontend",
        "admin_deployment_provider",
    )
    search_fields = ("name", "tenant_key", "domain", "admin_email")
    actions = (
        "redeploy_admin_frontends",
        "delete_admin_deployments",
    )
    readonly_fields = (
        "admin_frontend_url",
        "admin_deployment_provider",
        "admin_deployment_domain",
        "created_at",
        "updated_at",
    )
    formfield_overrides: ClassVar[dict] = {
        models.JSONField: {"widget": JSONEditorWidget},
    }

    def deployment_status(self, obj):
        if obj.admin_frontend_url:
            return "Deployed"
        return "Not deployed"

    deployment_status.short_description = "Deployment"
    fieldsets = (
        (
            "Tenant",
            {
                "fields": (
                    "name",
                    "tenant_key",
                    "domain",
                    "admin_email",
                    "admin_password",
                    "confirm_admin_password",
                    "module_preset",
                    "enabled_modules",
                    "sidebar_navigation",
                    "dashboard_widgets",
                    "seed_dummy_data",
                    "is_active",
                )
            },
        ),
        (
            "Public website access",
            {
                "fields": (
                    "public_read_resources",
                    "public_create_resources",
                ),
                "description": "Choose exactly which enabled resources the public website may read or submit. These controls can only narrow the platform-safe public contract.",
            },
        ),
        (
            "Brand identity",
            {
                "fields": (
                    "provision_admin_frontend",
                    "brand_name",
                    "admin_logo",
                    "admin_favicon",
                    "admin_login_background",
                    "login_message",
                    "support_url",
                ),
                "description": "Upload tenant branding once. Files are stored in the configured S3-compatible R2 bucket and loaded at runtime without redeployment.",
            },
        ),
        (
            "Colors and typography",
            {
                "fields": (
                    ("primary_color", "brand_contrast_color"),
                    ("secondary_color", "accent_color"),
                    ("background_color", "surface_color"),
                    ("text_color", "muted_text_color"),
                    ("border_color", "danger_color"),
                    ("font_family", "heading_font_family"),
                    "border_radius",
                ),
                "description": (
                    "These controls write directly into Theme JSON below. "
                    "Use the JSON editor for supported advanced theme keys."
                ),
            },
        ),
        (
            "Theme JSON",
            {
                "fields": ("admin_theme",),
                "description": (
                    "This is the saved runtime theme object delivered to the tenant "
                    "admin through /api/v1/tenant-config/."
                ),
            },
        ),
        (
            "Layout and behavior",
            {
                "fields": (
                    ("sidebar_position", "sidebar_style"),
                    ("content_width", "density"),
                    "show_workspace_name",
                    "show_breadcrumbs",
                    "show_sidebar_search",
                    "default_sidebar_collapsed",
                ),
            },
        ),
        (
            "Deployment",
            {
                "fields": (
                    "admin_frontend_url",
                    "admin_deployment_provider",
                    "admin_deployment_domain",
                ),
                "description": (
                    "Every tenant uses the same canonical admin-frontend repository. "
                    "Branding and presentation settings are fetched from the API at "
                    "runtime, so saving them does not require a tenant redeployment."
                ),
            },
        ),
        (
            "Advanced configuration",
            {
                "classes": ("collapse",),
                "fields": ("public_capabilities",),
                "description": "Raw public capability configuration for extensions and audit. Structured controls above remain authoritative when this form is saved.",
            },
        ),
        ("Audit", {"fields": ("created_at", "updated_at")}),
    )

    def save_model(self, request, obj, form, change):
        previous_admin_email = ""
        previous_assets = {}
        if change:
            previous = (
                TenantSite.objects.using("default")
                .only(
                    "admin_email",
                    "admin_logo",
                    "admin_favicon",
                    "admin_login_background",
                )
                .get(pk=obj.pk)
            )
            previous_admin_email = previous.admin_email.lower()
            previous_assets = {
                field: getattr(previous, field).name
                for field in (
                    "admin_logo",
                    "admin_favicon",
                    "admin_login_background",
                )
                if getattr(previous, field)
            }
        password = form.cleaned_data.get("admin_password")
        if password:
            User.objects.db_manager("default").create_user(
                email=obj.admin_email.lower().strip(),
                password=password,
                is_active=True,
            )
        super().save_model(request, obj, form, change)
        theme = normalized_admin_theme(obj.admin_theme)
        branding_fields = {
            "admin_logo": "logo_url",
            "admin_favicon": "favicon_url",
            "admin_login_background": "login_background_url",
        }
        theme_changed = False
        for field, theme_key in branding_fields.items():
            asset = getattr(obj, field)
            if asset:
                theme[theme_key] = asset.url
                theme_changed = True
            elif field in form.changed_data:
                theme[theme_key] = ""
                theme_changed = True
            old_name = previous_assets.get(field)
            if old_name and old_name != getattr(asset, "name", ""):
                getattr(obj, field).storage.delete(old_name)
        if theme_changed:
            obj.admin_theme = theme
            obj.save(using="default", update_fields=["admin_theme", "updated_at"])
        if change and tenant_database_path(obj.tenant_key).exists():
            from apps.cms.models import TenantMember, TenantRole

            alias = register_tenant_database(obj.tenant_key)
            with tenant_context(obj.tenant_key):
                TenantMember.objects.using(alias).update_or_create(
                    email=obj.admin_email.lower(),
                    defaults={
                        "role": TenantRole.SUPER_ADMIN,
                        "is_active": True,
                    },
                )
                if previous_admin_email != obj.admin_email.lower():
                    TenantMember.objects.using(alias).filter(
                        email__iexact=previous_admin_email
                    ).delete()
                for role, permissions in obj.role_permissions.items():
                    TenantRole.objects.using(alias).update_or_create(
                        name=role, defaults={"permissions": permissions}
                    )

    @admin.action(description="Redeploy selected tenant admin frontends")
    def redeploy_admin_frontends(self, request, queryset):
        from .tasks import redeploy_tenant_admin_task

        tenant_ids = list(queryset.values_list("pk", flat=True))
        for tenant_id in tenant_ids:
            transaction.on_commit(
                lambda tenant_id=tenant_id: redeploy_tenant_admin_task.delay(tenant_id)
            )
        self.message_user(
            request,
            f"Queued admin frontend redeployment for {len(tenant_ids)} tenant(s).",
        )

    @admin.action(description="Delete admin deployments for selected tenants")
    def delete_admin_deployments(self, request, queryset):
        from .tasks import delete_tenant_admin_task

        deployed = queryset.filter(admin_frontend_url__isnull=False).exclude(
            admin_frontend_url=""
        )
        tenant_ids = list(deployed.values_list("pk", flat=True))
        if not tenant_ids:
            self.message_user(
                request,
                "No tenants with active deployments were selected.",
                messages.WARNING,
            )
            return
        for tenant_id in tenant_ids:
            transaction.on_commit(
                lambda tenant_id=tenant_id: delete_tenant_admin_task.delay(tenant_id)
            )
        self.message_user(
            request,
            f"Queued admin frontend deletion for {len(tenant_ids)} tenant(s).",
        )

    def get_urls(self):
        urls = super().get_urls()
        custom_urls = [
            path(
                "<path:object_id>/manage-cms/",
                self.admin_site.admin_view(self.manage_cms),
                name="tenants_tenantsite_manage_cms",
            ),
            path(
                "<path:object_id>/cms/",
                self.admin_site.admin_view(self.cms_hub),
                name="tenants_tenantsite_cms_hub",
            ),
            path(
                "<path:object_id>/redeploy/",
                self.admin_site.admin_view(self.redeploy_admin_frontend),
                name="tenants_tenantsite_redeploy",
            ),
            path(
                "<path:object_id>/delete-deployment/",
                self.admin_site.admin_view(self.delete_admin_frontend),
                name="tenants_tenantsite_delete_deployment",
            ),
        ]
        return custom_urls + urls

    def manage_cms(self, request, object_id):
        tenant = self.get_object(request, object_id)
        if tenant is None:
            return HttpResponseRedirect(reverse("admin:tenants_tenantsite_changelist"))
        if not self.has_view_permission(request, tenant):
            raise PermissionDenied
        if request.method != "POST":
            return HttpResponseRedirect(
                reverse("admin:tenants_tenantsite_change", args=(tenant.pk,))
            )
        if not tenant.is_active:
            self.message_user(
                request,
                "Activate this tenant before managing its CMS content.",
                messages.WARNING,
            )
            return HttpResponseRedirect(
                reverse("admin:tenants_tenantsite_change", args=(tenant.pk,))
            )
        request.session[ADMIN_TENANT_SESSION_KEY] = tenant.tenant_key
        self.message_user(request, f"Now managing CMS content for {tenant.name}.")
        return HttpResponseRedirect(
            reverse("admin:tenants_tenantsite_cms_hub", args=(tenant.pk,))
        )

    def cms_hub(self, request, object_id):
        """Give control-plane staff a clear create/manage entry point for all CMS models."""
        tenant = self.get_object(request, object_id)
        if tenant is None:
            return HttpResponseRedirect(reverse("admin:tenants_tenantsite_changelist"))
        if not self.has_view_permission(request, tenant):
            raise PermissionDenied
        if not tenant.is_active:
            self.message_user(request, "Activate this tenant before managing CMS content.", messages.WARNING)
            return HttpResponseRedirect(
                reverse("admin:tenants_tenantsite_change", args=(tenant.pk,))
            )
        if request.session.get(ADMIN_TENANT_SESSION_KEY) != tenant.tenant_key:
            request.session[ADMIN_TENANT_SESSION_KEY] = tenant.tenant_key
            return HttpResponseRedirect(request.get_full_path())

        resources = []
        for model, model_admin in self.admin_site._registry.items():
            if model._meta.app_label != "cms" or not model_admin.has_view_permission(request):
                continue
            metadata = model._meta
            resources.append(
                {
                    "label": metadata.verbose_name_plural.capitalize(),
                    "manage_url": reverse(f"admin:{metadata.app_label}_{metadata.model_name}_changelist"),
                    "create_url": (
                        reverse(f"admin:{metadata.app_label}_{metadata.model_name}_add")
                        if model_admin.has_add_permission(request)
                        else ""
                    ),
                }
            )
        resources.sort(key=lambda resource: resource["label"])
        return TemplateResponse(
            request,
            "admin/tenants/tenantsite/cms_hub.html",
            {
                **self.admin_site.each_context(request),
                "title": f"Manage {tenant.name}",
                "tenant": tenant,
                "resources": resources,
            },
        )

    def delete_model(self, request, obj):
        """Delete all tenant-owned infrastructure before the control-plane row."""
        delete_tenant_resources(obj)
        if request.session.get(ADMIN_TENANT_SESSION_KEY) == obj.tenant_key:
            del request.session[ADMIN_TENANT_SESSION_KEY]
        super().delete_model(request, obj)

    def delete_queryset(self, request, queryset):
        for tenant in queryset:
            self.delete_model(request, tenant)

    def redeploy_admin_frontend(self, request, object_id):
        tenant = self.get_object(request, object_id)
        if tenant is None:
            return HttpResponseRedirect(reverse("admin:tenants_tenantsite_changelist"))
        if not self.has_change_permission(request, tenant):
            raise PermissionDenied
        if request.method != "POST":
            return HttpResponseRedirect(
                reverse("admin:tenants_tenantsite_change", args=(tenant.pk,))
            )
        transaction.on_commit(lambda: self._queue_redeployment(tenant.pk))
        self.message_user(
            request, f"Queued admin frontend redeployment for {tenant.name}."
        )
        return HttpResponseRedirect(
            reverse("admin:tenants_tenantsite_change", args=(tenant.pk,))
        )

    def delete_admin_frontend(self, request, object_id):
        tenant = self.get_object(request, object_id)
        if tenant is None:
            return HttpResponseRedirect(reverse("admin:tenants_tenantsite_changelist"))
        if not self.has_change_permission(request, tenant):
            raise PermissionDenied
        if request.method != "POST":
            return HttpResponseRedirect(
                reverse("admin:tenants_tenantsite_change", args=(tenant.pk,))
            )
        if not tenant.admin_frontend_url:
            self.message_user(
                request,
                f"{tenant.name} has no active deployment to delete.",
                messages.WARNING,
            )
            return HttpResponseRedirect(
                reverse("admin:tenants_tenantsite_change", args=(tenant.pk,))
            )
        transaction.on_commit(lambda: self._queue_deletion(tenant.pk))
        self.message_user(request, f"Queued admin frontend deletion for {tenant.name}.")
        return HttpResponseRedirect(
            reverse("admin:tenants_tenantsite_change", args=(tenant.pk,))
        )

    @staticmethod
    def _queue_redeployment(tenant_id):
        from .tasks import redeploy_tenant_admin_task

        redeploy_tenant_admin_task.delay(tenant_id)

    @staticmethod
    def _queue_deletion(tenant_id):
        from .tasks import delete_tenant_admin_task

        delete_tenant_admin_task.delay(tenant_id)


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
