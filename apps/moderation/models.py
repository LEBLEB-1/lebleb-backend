from django.conf import settings
from django.db import models
from django.db.models import Q

from apps.common.models import UUIDModel


class Report(UUIDModel):
    class Reason(models.TextChoices):
        UNSAFE = "unsafe", "Unsafe"
        SPAM = "spam", "Spam"
        MISLEADING = "misleading", "Misleading"
        OTHER = "other", "Other"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        ACTION_TAKEN = "action_taken", "Action taken"
        DISMISSED = "dismissed", "Dismissed"

    listing = models.ForeignKey(
        "listings.Listing",
        on_delete=models.CASCADE,
        related_name="reports",
    )
    reporter = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="submitted_reports",
    )
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="reviewed_reports",
        null=True,
        blank=True,
    )
    reason = models.CharField(max_length=100, choices=Reason.choices)
    description = models.TextField(blank=True)
    status = models.CharField(
        max_length=30,
        choices=Status.choices,
        default=Status.PENDING,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_note = models.TextField(blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["listing", "reporter"],
                condition=Q(status="pending"),
                name="one_pending_listing_report",
            ),
        ]

    def __str__(self):
        return f"Report {self.id} ({self.status})"


class AuditEvent(UUIDModel):
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="audit_events",
        null=True,
        blank=True,
    )
    action = models.CharField(max_length=64)
    target_type = models.CharField(max_length=50)
    target_id = models.UUIDField()
    reason = models.TextField(blank=True)
    occurred_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-occurred_at"]
        indexes = [
            models.Index(
                fields=["target_type", "target_id"],
                name="audit_target_idx",
            ),
            models.Index(fields=["-occurred_at"], name="audit_occurred_idx"),
        ]

    def __str__(self):
        return f"{self.action}: {self.target_type} {self.target_id}"
