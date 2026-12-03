from decimal import Decimal

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q
from django.utils import timezone

from apps.common.models import UUIDModel


LISTING_DURATION_CHOICES = (
    (60, "1 hour"),
    (300, "5 hours"),
    (1440, "1 day"),
    (10080, "1 week"),
)
ALLOWED_LISTING_DURATIONS = tuple(
    duration for duration, _ in LISTING_DURATION_CHOICES
)


class Listing(UUIDModel):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        ACTIVE = "active", "Active"
        SOLD = "sold", "Sold"
        EXPIRED = "expired", "Expired"
        REMOVED = "removed", "Removed"
        SUSPENDED = "suspended", "Suspended"

    seller = models.ForeignKey(
        "sellers.SellerProfile",
        on_delete=models.PROTECT,
        related_name="listings",
    )
    category = models.ForeignKey(
        "categories.Category",
        on_delete=models.PROTECT,
        related_name="listings",
    )
    area = models.ForeignKey(
        "locations.Area",
        on_delete=models.PROTECT,
        related_name="listings",
    )
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    price = models.DecimalField(max_digits=12, decimal_places=2)
    quantity_available = models.DecimalField(max_digits=12, decimal_places=3)
    quantity_unit = models.CharField(max_length=30)
    latitude = models.DecimalField(
        max_digits=9,
        decimal_places=6,
        validators=[
            MinValueValidator(Decimal("-90")),
            MaxValueValidator(Decimal("90")),
        ],
    )
    longitude = models.DecimalField(
        max_digits=9,
        decimal_places=6,
        validators=[
            MinValueValidator(Decimal("-180")),
            MaxValueValidator(Decimal("180")),
        ],
    )
    location_details = models.CharField(max_length=250, blank=True)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.DRAFT,
    )
    duration_minutes = models.PositiveSmallIntegerField(
        choices=LISTING_DURATION_CHOICES,
    )
    created_at = models.DateTimeField(default=timezone.now, editable=False)
    expires_at = models.DateTimeField()
    sold_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status", "expires_at"], name="listing_status_exp_idx"),
            models.Index(fields=["seller", "status"], name="listing_seller_status_idx"),
            models.Index(
                fields=["category", "status", "expires_at"],
                name="listing_cat_status_exp_idx",
            ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(price__gte=0),
                name="listing_price_nonnegative",
            ),
            models.CheckConstraint(
                condition=Q(quantity_available__gte=0),
                name="listing_qty_nonnegative",
            ),
            models.CheckConstraint(
                condition=Q(duration_minutes__in=ALLOWED_LISTING_DURATIONS),
                name="listing_duration_allowed",
            ),
            models.CheckConstraint(
                condition=Q(latitude__gte=-90) & Q(latitude__lte=90),
                name="listing_latitude_valid",
            ),
            models.CheckConstraint(
                condition=Q(longitude__gte=-180) & Q(longitude__lte=180),
                name="listing_longitude_valid",
            ),
        ]

    def __str__(self):
        return self.title


class ListingImage(UUIDModel):
    listing = models.ForeignKey(
        Listing,
        on_delete=models.CASCADE,
        related_name="images",
    )
    storage_key = models.CharField(max_length=512)
    mime_type = models.CharField(max_length=100)
    file_size = models.PositiveBigIntegerField()
    display_order = models.PositiveSmallIntegerField(default=0)
    is_primary = models.BooleanField(default=False)

    class Meta:
        ordering = ["display_order", "id"]

    def __str__(self):
        return self.storage_key


class ListingStatusHistory(UUIDModel):
    listing = models.ForeignKey(
        Listing,
        on_delete=models.CASCADE,
        related_name="status_history",
    )
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="listing_status_changes",
        null=True,
        blank=True,
    )
    old_status = models.CharField(max_length=20, blank=True)
    new_status = models.CharField(max_length=20)
    reason = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.listing_id}: {self.old_status} -> {self.new_status}"
