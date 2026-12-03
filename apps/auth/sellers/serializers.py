from rest_framework import serializers

from apps.common.idempotency import get_idempotency_key
from apps.locations.models import Area

from .models import SellerApplication, SellerProfile
from .services import submit_seller_application


class SellerProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model = SellerProfile
        fields = (
            "id",
            "display_name",
            "seller_type",
            "business_name",
            "public_phone",
            "description",
            "area",
            "created_at",
        )
        read_only_fields = fields

    area = serializers.PrimaryKeyRelatedField(read_only=True)


class SellerApplicationSerializer(serializers.ModelSerializer):
    area = serializers.PrimaryKeyRelatedField(
        queryset=Area.objects.all(),
        required=False,
        allow_null=True,
    )

    class Meta:
        model = SellerApplication
        fields = (
            "id",
            "proposed_display_name",
            "seller_type",
            "business_name",
            "contact_phone",
            "description",
            "area",
            "status",
            "created_at",
            "updated_at",
            "reviewed_by",
            "reviewed_at",
            "rejection_reason",
        )
        read_only_fields = (
            "id",
            "status",
            "created_at",
            "updated_at",
            "reviewed_by",
            "reviewed_at",
            "rejection_reason",
        )

    def create(self, validated_data):
        return submit_seller_application(
            applicant=self.context["request"].user,
            application_data=validated_data,
            idempotency_key=get_idempotency_key(self.context["request"]),
        )


class ReviewSellerApplicationSerializer(serializers.Serializer):
    decision = serializers.ChoiceField(choices=("approve", "reject"))
    review_notes = serializers.CharField(
        max_length=2000,
        required=False,
        allow_blank=True,
    )
    rejection_reason = serializers.CharField(
        max_length=2000,
        required=False,
        allow_blank=True,
    )

    def validate(self, attrs):
        if attrs["decision"] == "reject" and not attrs.get(
            "rejection_reason", ""
        ).strip():
            raise serializers.ValidationError(
                {
                    "rejection_reason": (
                        "A clear rejection reason is required so the applicant "
                        "can correct and resubmit."
                    )
                }
            )
        if attrs["decision"] == "approve" and attrs.get("rejection_reason"):
            raise serializers.ValidationError(
                {"rejection_reason": "Rejection reasons are only valid for rejection."}
            )
        return attrs
