from django.contrib import admin
from apps.base.admin import BaseAdmin
from .models import CustomUser


class CustomUserAdmin(BaseAdmin):
    list_display = (
        "email",
        "first_name",
        "last_name",
        "is_active",
        "is_staff",
        "created_at",
    )
    search_fields = ("email", "first_name", "last_name")
    list_filter = ("is_active", "is_staff", "created_at")
    ordering = ("-created_at",)


admin.site.register(CustomUser, CustomUserAdmin)
