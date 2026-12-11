from django.contrib.auth import get_user_model
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from .roles import MODERATORS, PLATFORM_ADMINS


User = get_user_model()


class ManagedUserSerializer(serializers.ModelSerializer):
    roles = serializers.SerializerMethodField()
    is_platform_owner = serializers.BooleanField(
        source="is_superuser",
        read_only=True,
    )

    class Meta:
        model = User
        fields = (
            "id",
            "username",
            "first_name",
            "last_name",
            "email",
            "phone_number",
            "is_active",
            "is_platform_owner",
            "roles",
            "created_at",
        )
        read_only_fields = fields

    @extend_schema_field(serializers.ListField(child=serializers.CharField()))
    def get_roles(self, user):
        return list(user.groups.order_by("name").values_list("name", flat=True))


class UserStatusChangeSerializer(serializers.Serializer):
    is_active = serializers.BooleanField()
    reason = serializers.CharField(max_length=2000)


class PrivilegedRoleChangeSerializer(serializers.Serializer):
    role = serializers.ChoiceField(choices=(PLATFORM_ADMINS, MODERATORS))
    action = serializers.ChoiceField(choices=("grant", "revoke"))
    reason = serializers.CharField(max_length=2000)
