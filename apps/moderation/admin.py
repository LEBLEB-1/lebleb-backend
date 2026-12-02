from django.contrib import admin

from apps.common.admin import ReadOnlyModelAdmin

from .models import AuditEvent, Report


@admin.register(Report)
class ReportAdmin(ReadOnlyModelAdmin):
    list_display = ("listing", "reporter", "reason", "status", "created_at")
    list_filter = ("status", "created_at")
    search_fields = ("listing__title", "reason", "description")
    readonly_fields = ("created_at",)


@admin.register(AuditEvent)
class AuditEventAdmin(ReadOnlyModelAdmin):
    list_display = ("action", "target_type", "target_id", "actor", "occurred_at")
    list_filter = ("action", "target_type", "occurred_at")
    search_fields = ("target_id", "reason", "actor__username")
    readonly_fields = ("occurred_at",)
