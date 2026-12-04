from rest_framework import serializers

from .models import SellerProfile


class ManagedSellerSerializer(serializers.ModelSerializer):
    user = serializers.UUIDField(source="user_id", read_only=True)
    user_is_active = serializers.BooleanField(source="user.is_active", read_only=True)
    area = serializers.PrimaryKeyRelatedField(read_only=True)

    class Meta:
        model = SellerProfile
        fields = (
            "id",
            "user",
            "user_is_active",
            "display_name",
            "seller_type",
            "business_name",
            "public_phone",
            "description",
            "area",
            "approval_status",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields


class SellerStatusChangeSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=2000)
