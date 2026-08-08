from django.contrib import admin

from apps.tenants.context import get_current_tenant_key

from .models import MediaBlock, ModuleRecord, Navigation, Page, Post, TenantMember, TenantRole


class TenantScopedAdmin(admin.ModelAdmin):
    """Expose tenant records in Django admin only when its host resolves a tenant."""

    def get_queryset(self, request):
        if not get_current_tenant_key():
            return self.model.objects.none()
        return super().get_queryset(request)


@admin.register(TenantRole)
class TenantRoleAdmin(TenantScopedAdmin):
    list_display = ("name", "created_at", "updated_at")


@admin.register(TenantMember)
class TenantMemberAdmin(TenantScopedAdmin):
    list_display = ("email", "role", "is_active", "updated_at")
    list_filter = ("role", "is_active")
    search_fields = ("email",)


@admin.register(Page)
class PageAdmin(TenantScopedAdmin):
    list_display = ("title", "slug", "status", "updated_at")
    list_filter = ("status",)
    search_fields = ("title", "slug")


@admin.register(Post)
class PostAdmin(PageAdmin):
    pass


@admin.register(Navigation)
class NavigationAdmin(TenantScopedAdmin):
    list_display = ("name", "slug", "updated_at")
    search_fields = ("name", "slug")


@admin.register(MediaBlock)
class MediaBlockAdmin(TenantScopedAdmin):
    list_display = ("title", "file", "alt_text", "created_at")
    search_fields = ("title", "alt_text")


@admin.register(ModuleRecord)
class ModuleRecordAdmin(TenantScopedAdmin):
    list_display = ("title", "module_key", "resource_type", "status", "visibility", "updated_at")
    list_filter = ("module_key", "resource_type", "status", "visibility")
    search_fields = ("title", "slug")
