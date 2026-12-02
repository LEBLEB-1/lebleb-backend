from django.contrib import admin

from apps.common.admin import ReadOnlyModelAdmin

from .models import SellerApplication, SellerProfile


@admin.register(SellerApplication)
class SellerApplicationAdmin(ReadOnlyModelAdmin):
    list_display = (
        "display_name",
        "applicant",
        "status",
        "submitted_at",
        "reviewed_by",
    )
    list_filter = ("status", "submitted_at")
    search_fields = ("display_name", "business_name", "public_phone")
    readonly_fields = ("submitted_at",)


@admin.register(SellerProfile)
class SellerProfileAdmin(admin.ModelAdmin):
    list_display = ("display_name", "seller_type", "user", "public_phone")
    list_filter = ("seller_type",)
    search_fields = ("display_name", "business_name", "public_phone")
