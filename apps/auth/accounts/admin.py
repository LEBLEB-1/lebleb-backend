from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin

from .models import User


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    list_display = (
        "username",
        "phone_number",
        "email",
        "is_staff",
        "is_active",
    )
    fieldsets = DjangoUserAdmin.fieldsets + (
        (
            "Phone contact",
            {"fields": ("phone_number", "phone_verified_at")},
        ),
        (
            "Record timestamps",
            {"fields": ("created_at", "updated_at")},
        ),
    )
    readonly_fields = ("created_at", "updated_at")
