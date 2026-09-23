from django import forms
from django.contrib import admin
from django.core.exceptions import PermissionDenied
from django.db import models
from django_json_widget.widgets import JSONEditorWidget

from apps.tenants.context import get_current_tenant_key
from apps.tenants.services.account_email import send_member_invitation

from .models import (
    CmsRecordActivity,
    CmsRecordAttachment,
    CmsRecordNote,
    CmsRecordTag,
    CmsWorkflowLink,
    CmsTag,
    MediaBlock,
    Navigation,
    Page,
    Post,
    TenantMember,
    TenantRole,
)
from .audit import delete_record_context, move_record_context
from .module_api import CANONICAL_RESOURCE_PATHS
from .resource_models import RESOURCE_MODELS, SUPPORT_MODELS


RESOURCE_PATH_BY_MODEL = {
    RESOURCE_MODELS[module_resource]: resource_path
    for resource_path, module_resource in CANONICAL_RESOURCE_PATHS.items()
    if module_resource in RESOURCE_MODELS
}


class TenantScopedAdmin(admin.ModelAdmin):
    """Expose CMS records only after an administrator selects a tenant."""

    change_list_template = "admin/cms/tenant_change_list.html"
    change_form_template = "admin/cms/tenant_change_form.html"

    def _has_tenant(self):
        return bool(get_current_tenant_key())

    def has_module_permission(self, request):
        return self._has_tenant() and super().has_module_permission(request)

    def has_view_permission(self, request, obj=None):
        return self._has_tenant() and super().has_view_permission(request, obj)

    def has_add_permission(self, request):
        return self._has_tenant() and super().has_add_permission(request)

    def has_change_permission(self, request, obj=None):
        return self._has_tenant() and super().has_change_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        return self._has_tenant() and super().has_delete_permission(request, obj)

    def get_queryset(self, request):
        if not self._has_tenant():
            return self.model.objects.none()
        return super().get_queryset(request)

    def save_model(self, request, obj, form, change):
        if not self._has_tenant():
            raise PermissionDenied("Select a tenant before managing CMS content.")
        super().save_model(request, obj, form, change)

    def delete_model(self, request, obj):
        if not self._has_tenant():
            raise PermissionDenied("Select a tenant before managing CMS content.")
        super().delete_model(request, obj)

    def delete_queryset(self, request, queryset):
        if not self._has_tenant():
            raise PermissionDenied("Select a tenant before managing CMS content.")
        super().delete_queryset(request, queryset)

    def _tenant_context(self, request, extra_context=None):
        return {**(extra_context or {}), "selected_tenant": request.tenant}

    def changelist_view(self, request, extra_context=None):
        return super().changelist_view(
            request, self._tenant_context(request, extra_context)
        )

    def changeform_view(self, request, object_id=None, form_url="", extra_context=None):
        return super().changeform_view(
            request,
            object_id,
            form_url,
            self._tenant_context(request, extra_context),
        )


class TenantRoleForm(forms.ModelForm):
    permissions = forms.JSONField(
        required=False,
        widget=forms.Textarea(attrs={"rows": 4}),
        initial=[],
    )

    class Meta:
        model = TenantRole
        fields = "__all__"

    def clean_permissions(self):
        return self.cleaned_data.get("permissions") or []


@admin.register(TenantRole)
class TenantRoleAdmin(TenantScopedAdmin):
    form = TenantRoleForm
    list_display = ("name", "created_at", "updated_at")
    readonly_fields = ("created_at", "updated_at")


@admin.register(TenantMember)
class TenantMemberAdmin(TenantScopedAdmin):
    list_display = ("email", "role", "is_active", "updated_at")
    list_filter = ("role", "is_active")
    search_fields = ("email",)
    readonly_fields = ("created_at", "updated_at")

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        if not change:
            send_member_invitation(request.tenant, obj.email)

    def has_delete_permission(self, request, obj=None):
        if obj and obj.email.lower() == request.tenant.admin_email.lower():
            return False
        return super().has_delete_permission(request, obj)


@admin.register(Page)
class PageAdmin(TenantScopedAdmin):
    list_display = ("title", "slug", "status", "updated_at")
    list_filter = ("status",)
    search_fields = ("title", "slug")
    readonly_fields = ("created_at", "updated_at")
    formfield_overrides = {models.JSONField: {"widget": JSONEditorWidget}}
    fieldsets = (
        (None, {"fields": ("title", "slug", "status", "published_at")}),
        ("Content", {"fields": ("excerpt", "content", "seo")}),
        ("Audit", {"fields": ("created_at", "updated_at")}),
    )


@admin.register(Post)
class PostAdmin(PageAdmin):
    fieldsets = (
        (None, {"fields": ("title", "slug", "status", "published_at")}),
        (
            "Content",
            {
                "fields": (
                    "excerpt",
                    "content",
                    "author_name",
                    "featured_image",
                    "tags",
                )
            },
        ),
        ("Audit", {"fields": ("created_at", "updated_at")}),
    )


@admin.register(Navigation)
class NavigationAdmin(TenantScopedAdmin):
    list_display = ("name", "slug", "updated_at")
    search_fields = ("name", "slug")
    readonly_fields = ("created_at", "updated_at")
    formfield_overrides = {models.JSONField: {"widget": JSONEditorWidget}}
    fieldsets = (
        (None, {"fields": ("name", "slug", "items")}),
        ("Audit", {"fields": ("created_at", "updated_at")}),
    )


@admin.register(MediaBlock)
class MediaBlockAdmin(TenantScopedAdmin):
    list_display = ("title", "file", "alt_text", "created_at")
    search_fields = ("title", "alt_text")
    readonly_fields = ("created_at", "updated_at")
    formfield_overrides = {models.JSONField: {"widget": JSONEditorWidget}}
    fieldsets = (
        (None, {"fields": ("title", "file", "alt_text", "metadata")}),
        ("Audit", {"fields": ("created_at", "updated_at")}),
    )


class ConcreteResourceAdmin(TenantScopedAdmin):
    """Tenant-scoped Django Admin for every concrete optional-module model."""

    list_display = ("title", "slug", "status", "visibility", "updated_at")
    list_filter = ("status", "visibility")
    search_fields = ("title", "slug")
    readonly_fields = ("created_at", "updated_at")
    formfield_overrides = {models.JSONField: {"widget": JSONEditorWidget}}

    @property
    def resource_path(self):
        return RESOURCE_PATH_BY_MODEL[self.model]

    def save_model(self, request, obj, form, change):
        old_slug = None
        if change:
            old_slug = self.model.objects.only("slug").get(pk=obj.pk).slug
        super().save_model(request, obj, form, change)
        move_record_context(self.resource_path, old_slug, obj.slug)

    def delete_model(self, request, obj):
        delete_record_context(self.resource_path, obj.slug)
        super().delete_model(request, obj)

    def delete_queryset(self, request, queryset):
        for obj in queryset.only("slug"):
            delete_record_context(self.resource_path, obj.slug)
        super().delete_queryset(request, queryset)


class SupportResourceAdmin(TenantScopedAdmin):
    readonly_fields = ("created_at", "updated_at")
    formfield_overrides = {models.JSONField: {"widget": JSONEditorWidget}}


for _resource_model in RESOURCE_MODELS.values():
    # Core publishable models have dedicated admin classes below.
    if _resource_model is Post:
        continue
    admin.site.register(_resource_model, ConcreteResourceAdmin)
for _support_model in SUPPORT_MODELS:
    admin.site.register(_support_model, SupportResourceAdmin)

for _shared_model in (
    CmsTag,
    CmsRecordTag,
    CmsRecordNote,
    CmsRecordAttachment,
    CmsRecordActivity,
    CmsWorkflowLink,
):
    admin.site.register(_shared_model, SupportResourceAdmin)
