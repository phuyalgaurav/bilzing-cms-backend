from django.contrib import admin


class BaseAdmin(admin.ModelAdmin):
    list_display = ("idx", "created_at", "updated_at")
    readonly_fields = ("created_at", "updated_at")
    date_hierarchy = "created_at"
    ordering = ("-created_at",)
