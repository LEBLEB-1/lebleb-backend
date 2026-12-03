from django.conf import settings
from django.db import models
from django.db.models import Q

from apps.common.models import UUIDModel


class SellerApplication(UUIDModel):
    class SellerType(models.TextChoices):
        INDIVIDUAL = "individual", "Individual"
        BUSINESS = "business", "Business"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="seller_applications",
    )
    proposed_display_name = models.CharField(max_length=150)
    seller_type = models.CharField(max_length=20, choices=SellerType.choices)
    business_name = models.CharField(max_length=200, blank=True)
    contact_phone = models.CharField(max_length=20)
    description = models.TextField(blank=True)
    area = models.ForeignKey(
        "locations.Area",
        on_delete=models.SET_NULL,
        related_name="seller_applications",
        null=True,
        blank=True,
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="reviewed_seller_applications",
        null=True,
        blank=True,
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_notes = models.TextField(blank=True)
    rejection_reason = models.TextField(blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["user"],
                condition=Q(status="pending"),
                name="one_pending_seller_application",
            ),
        ]
        permissions = [
            ("review_seller_application", "Can review seller applications"),
            ("approve_seller", "Can approve seller applications"),
            ("reject_seller", "Can reject seller applications"),
            ("view_seller_applications", "Can view all seller applications"),
        ]

    def __str__(self):
        return f"{self.proposed_display_name} ({self.status})"


class SellerProfile(UUIDModel):
    class ApprovalStatus(models.TextChoices):
        APPROVED = "approved", "Approved"
        SUSPENDED = "suspended", "Suspended"
        REVOKED = "revoked", "Revoked"

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="seller_profile",
    )
    display_name = models.CharField(max_length=150)
    seller_type = models.CharField(
        max_length=20,
        choices=SellerApplication.SellerType.choices,
    )
    business_name = models.CharField(max_length=200, blank=True)
    public_phone = models.CharField(max_length=20)
    description = models.TextField(blank=True)
    area = models.ForeignKey(
        "locations.Area",
        on_delete=models.SET_NULL,
        related_name="seller_profiles",
        null=True,
        blank=True,
    )
    approval_status = models.CharField(
        max_length=20,
        choices=ApprovalStatus.choices,
        default=ApprovalStatus.SUSPENDED,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["display_name"]

    def __str__(self):
        return self.display_name
