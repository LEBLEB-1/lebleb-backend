from django.contrib import admin

from apps.common.admin import ReadOnlyModelAdmin

from .models import SellerApplication, SellerProfile


@admin.register(SellerApplication)
class SellerApplicationAdmin(ReadOnlyModelAdmin):
    list_display = (
        "proposed_display_name",
        "user",
        "status",
        "created_at",
        "reviewed_by",
    )
    list_filter = ("status", "created_at")
    search_fields = ("proposed_display_name", "business_name", "contact_phone")
    readonly_fields = ("created_at", "updated_at")


@admin.register(SellerProfile)
class SellerProfileAdmin(admin.ModelAdmin):
    list_display = ("display_name", "seller_type", "user", "public_phone")
    list_filter = ("seller_type", "approval_status")
    search_fields = ("display_name", "business_name", "public_phone")
    readonly_fields = (
        "user",
        "display_name",
        "seller_type",
        "business_name",
        "public_phone",
        "description",
        "area",
        "approval_status",
        "created_at",
        "updated_at",
    )
