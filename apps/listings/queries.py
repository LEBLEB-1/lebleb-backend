from django.db.models import Q, QuerySet
from django.http import QueryDict
from django.utils import timezone
from rest_framework import serializers
from rest_framework.exceptions import ValidationError

from .models import Listing


def base_listing_queryset() -> QuerySet[Listing]:
    return Listing.objects.select_related(
        "seller",
        "seller__user",
        "category",
        "area",
    )


def public_listing_queryset() -> QuerySet[Listing]:
    return base_listing_queryset().filter(
        status=Listing.Status.ACTIVE,
        expires_at__gt=timezone.now(),
        seller__approval_status="approved",
    )


def apply_listing_filters(
    queryset: QuerySet[Listing],
    params: QueryDict,
) -> QuerySet[Listing]:
    category = params.get("category")
    area = params.get("area")
    search = params.get("q")

    if category:
        category_id = serializers.UUIDField().run_validation(category)
        queryset = queryset.filter(category_id=category_id)
    if area:
        area_id = serializers.UUIDField().run_validation(area)
        queryset = queryset.filter(area_id=area_id)
    if search:
        queryset = queryset.filter(
            Q(title__icontains=search) | Q(description__icontains=search)
        )

    ordering = params.get("ordering")
    if ordering:
        allowed_ordering = {"created_at", "expires_at", "price"}
        field = ordering.removeprefix("-")
        if field not in allowed_ordering:
            raise ValidationError(
                {"ordering": "Use created_at, expires_at, or price."}
            )
        queryset = queryset.order_by(ordering)
    return queryset
