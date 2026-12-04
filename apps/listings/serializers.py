from decimal import Decimal

from rest_framework import serializers

from apps.auth.sellers.serializers import SellerProfileSerializer
from apps.categories.models import Category
from apps.categories.serializers import CategorySerializer

from .models import Listing


class ListingWriteSerializer(serializers.ModelSerializer):
    category = serializers.PrimaryKeyRelatedField(
        queryset=Category.objects.filter(is_active=True),
        error_messages={
            "does_not_exist": "Choose an existing active category UUID.",
            "incorrect_type": "Provide a category UUID.",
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
    location_details = serializers.CharField(max_length=250, allow_blank=False)

    class Meta:
        model = Listing
        fields = (
            "title",
            "description",
            "price",
            "quantity_available",
            "quantity_unit",
            "location_details",
            "duration_minutes",
            "category",
        )

    def validate(self, attrs):
        retired_fields = {"latitude", "longitude", "area"}.intersection(
            self.initial_data
        )
        if retired_fields:
            raise serializers.ValidationError(
                {
                    field: "This field is no longer supported; provide location_details."
                    for field in sorted(retired_fields)
                }
            )
        return attrs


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
            "location_details",
            "category",
        )


class ListingReadSerializer(serializers.ModelSerializer):
    seller = SellerProfileSerializer(read_only=True)
    category = CategorySerializer(read_only=True)

    class Meta:
        model = Listing
        fields = (
            "id",
            "seller",
            "category",
            "title",
            "description",
            "price",
            "quantity_available",
            "quantity_unit",
            "location_details",
            "status",
            "duration_minutes",
            "created_at",
            "expires_at",
            "sold_at",
        )
