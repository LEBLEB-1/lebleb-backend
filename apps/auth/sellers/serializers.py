from rest_framework import serializers

from apps.common.idempotency import get_idempotency_key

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
            "created_at",
        )


class SellerApplicationSerializer(serializers.ModelSerializer):
    class Meta:
        model = SellerApplication
        fields = (
            "id",
            "display_name",
            "seller_type",
            "business_name",
            "public_phone",
            "status",
            "submitted_at",
            "reviewed_by",
            "reviewed_at",
            "review_note",
        )
        read_only_fields = (
            "id",
            "status",
            "submitted_at",
            "reviewed_by",
            "reviewed_at",
            "review_note",
        )

    def create(self, validated_data):
        return submit_seller_application(
            applicant=self.context["request"].user,
            application_data=validated_data,
            idempotency_key=get_idempotency_key(self.context["request"]),
        )


class ReviewSellerApplicationSerializer(serializers.Serializer):
    decision = serializers.ChoiceField(choices=("approve", "reject"))
    review_note = serializers.CharField(max_length=2000, allow_blank=False)
