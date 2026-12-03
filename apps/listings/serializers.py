from decimal import Decimal, ROUND_HALF_UP

from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.auth.sellers.serializers import SellerProfileSerializer
from apps.categories.models import Category
from apps.categories.serializers import CategorySerializer
from apps.locations.models import Area
from apps.locations.serializers import AreaSerializer

from .models import Listing


class ListingWriteSerializer(serializers.ModelSerializer):
    category = serializers.PrimaryKeyRelatedField(
        queryset=Category.objects.filter(is_active=True),
        error_messages={
            "does_not_exist": "Choose an existing active category UUID.",
            "incorrect_type": "Provide a category UUID.",
        },
    )
    area = serializers.PrimaryKeyRelatedField(
        queryset=Area.objects.all(),
        error_messages={
            "does_not_exist": "Choose an existing area UUID from GET /api/v1/areas/.",
            "incorrect_type": "Provide an area UUID.",
        },
    )
    price = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
        min_value=Decimal("0"),
    )
    quantity_available = serializers.DecimalField(
        max_digits=12,
        decimal_places=3,
        min_value=Decimal("0"),
    )

    class Meta:
        model = Listing
        fields = (
            "title",
            "description",
            "price",
            "quantity_available",
            "quantity_unit",
            "latitude",
            "longitude",
            "location_details",
            "duration_minutes",
            "category",
            "area",
        )


class ListingCreateSerializer(ListingWriteSerializer):
    pass


class ListingUpdateSerializer(ListingWriteSerializer):
    class Meta(ListingWriteSerializer.Meta):
        fields = (
            "title",
            "description",
            "price",
            "quantity_available",
            "quantity_unit",
            "latitude",
            "longitude",
            "location_details",
            "category",
            "area",
        )


class ListingReadSerializer(serializers.ModelSerializer):
    seller = SellerProfileSerializer(read_only=True)
    category = CategorySerializer(read_only=True)
    area = AreaSerializer(read_only=True)
    latitude = serializers.SerializerMethodField()
    longitude = serializers.SerializerMethodField()

    class Meta:
        model = Listing
        fields = (
            "id",
            "seller",
            "category",
            "area",
            "title",
            "description",
            "price",
            "quantity_available",
            "quantity_unit",
            "latitude",
            "longitude",
            "location_details",
            "status",
            "duration_minutes",
            "created_at",
            "expires_at",
            "sold_at",
        )

    @extend_schema_field(OpenApiTypes.STR)
    def get_latitude(self, listing):
        return self._format_coordinate(listing.latitude, listing)

    @extend_schema_field(OpenApiTypes.STR)
    def get_longitude(self, listing):
        return self._format_coordinate(listing.longitude, listing)

    def _format_coordinate(self, value, listing):
        request = self.context.get("request")
        is_owner = bool(
            request
            and request.user.is_authenticated
            and listing.seller.user_id == request.user.pk
        )
        if is_owner:
            return format(value, "f")
        approximate = value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        return format(approximate, "f")
