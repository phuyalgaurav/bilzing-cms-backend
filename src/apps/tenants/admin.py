import json
import re

from django import forms
from django.contrib import admin, messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.core import signing
from django.db import transaction
from django.core.validators import URLValidator
from django.db import models
from django.http import HttpResponseRedirect
from django.urls import path, reverse
from django_json_widget.widgets import JSONEditorWidget

from .models import DeploymentLog, TenantSite
from .modules import BASE_MODULES, MODULE_CATALOG, PRESETS, resolve_modules
from .services.brevo_email import send_admin_invitation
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
    logo_url = forms.URLField(
        required=False,
        label="Admin logo URL",
        help_text=(
            "A public HTTP(S) image URL shown in this tenant's admin sidebar. "
            "It is included in the next deployment."
        ),
    )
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
            self.initial["logo_url"] = self.initial["admin_theme"]["logo_url"]
        elif not self.is_bound:
            self.initial["enabled_modules"] = resolve_modules(
                "general_business"
            ).enabled_modules
            self.initial["admin_theme"] = default_admin_theme()
            self.initial["logo_url"] = ""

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

    def clean(self):
        cleaned_data = super().clean()
        theme = cleaned_data.get("admin_theme")
        if isinstance(theme, dict):
            theme["logo_url"] = cleaned_data.get("logo_url", "")
            cleaned_data["admin_theme"] = theme
        return cleaned_data

    class Media:
        js = ("tenants/admin/tenant_modules.js",)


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
        "resend_invitations",
        "send_login_links",
    )
    readonly_fields = (
        "admin_frontend_url",
        "admin_deployment_provider",
        "created_at",
        "updated_at",
    )
    formfield_overrides = {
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
                    "logo_url",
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

    @admin.action(description="Resend invitation emails to selected tenants")
    def resend_invitations(self, request, queryset):
        from .tasks import resend_invitation_task

        tenant_ids = list(queryset.values_list("pk", flat=True))
        for tenant_id in tenant_ids:
            transaction.on_commit(
                lambda tenant_id=tenant_id: resend_invitation_task.delay(tenant_id)
            )
        self.message_user(
            request,
            f"Queued invitation resend for {len(tenant_ids)} tenant(s).",
        )

    @admin.action(description="Send login links to selected tenant admins")
    def send_login_links(self, request, queryset):
        from .tasks import send_login_link_task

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
                lambda tenant_id=tenant_id: send_login_link_task.delay(tenant_id)
            )
        self.message_user(
            request,
            f"Queued login link send for {len(tenant_ids)} tenant(s).",
        )

    def get_urls(self):
        urls = super().get_urls()
        custom_urls = [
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
            path(
                "<path:object_id>/resend-invitation/",
                self.admin_site.admin_view(self.resend_invitation),
                name="tenants_tenantsite_resend_invitation",
            ),
            path(
                "<path:object_id>/send-login-link/",
                self.admin_site.admin_view(self.send_login_link),
                name="tenants_tenantsite_send_login_link",
            ),
        ]
        return custom_urls + urls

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
        transaction.on_commit(
            lambda: self._queue_redeployment(tenant.pk)
        )
        self.message_user(request, f"Queued admin frontend redeployment for {tenant.name}.")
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

    def resend_invitation(self, request, object_id):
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
                f"{tenant.name} has no admin frontend deployed. Deploy first before sending invitations.",
                messages.WARNING,
            )
            return HttpResponseRedirect(
                reverse("admin:tenants_tenantsite_change", args=(tenant.pk,))
            )
        transaction.on_commit(lambda: self._queue_resend_invitation(tenant.pk))
        self.message_user(
            request, f"Queued invitation resend for {tenant.name}."
        )
        return HttpResponseRedirect(
            reverse("admin:tenants_tenantsite_change", args=(tenant.pk,))
        )

    def send_login_link(self, request, object_id):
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
                f"{tenant.name} has no admin frontend deployed. Deploy first before sending login links.",
                messages.WARNING,
            )
            return HttpResponseRedirect(
                reverse("admin:tenants_tenantsite_change", args=(tenant.pk,))
            )
        transaction.on_commit(lambda: self._queue_send_login_link(tenant.pk))
        self.message_user(
            request, f"Queued login link send for {tenant.name}."
        )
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

    @staticmethod
    def _queue_resend_invitation(tenant_id):
        from .tasks import resend_invitation_task

        resend_invitation_task.delay(tenant_id)

    @staticmethod
    def _queue_send_login_link(tenant_id):
        from .tasks import send_login_link_task

        send_login_link_task.delay(tenant_id)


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
