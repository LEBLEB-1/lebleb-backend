from django.contrib import admin

from apps.common.admin import ReadOnlyModelAdmin

from .models import Listing, ListingImage, ListingStatusHistory


@admin.register(Listing)
class ListingAdmin(ReadOnlyModelAdmin):
    list_display = ("title", "seller", "category", "status", "expires_at")
    list_filter = ("status", "category")
    search_fields = (
        "title",
        "description",
        "location_details",
        "seller__display_name",
    )
    readonly_fields = ("created_at",)


@admin.register(ListingImage)
class ListingImageAdmin(admin.ModelAdmin):
    list_display = ("listing", "storage_key", "display_order", "is_primary")
    list_filter = ("is_primary",)
    search_fields = ("storage_key", "listing__title")


@admin.register(ListingStatusHistory)
class ListingStatusHistoryAdmin(ReadOnlyModelAdmin):
    list_display = ("listing", "old_status", "new_status", "changed_by", "created_at")
    list_filter = ("new_status", "created_at")
    search_fields = ("listing__title", "reason")
    readonly_fields = ("created_at",)
