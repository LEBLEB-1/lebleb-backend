from rest_framework import serializers

from .models import Area


class AreaSerializer(serializers.ModelSerializer):
    parent = serializers.PrimaryKeyRelatedField(
        queryset=Area.objects.all(),
        required=False,
        allow_null=True,
        error_messages={
            "does_not_exist": "Choose an existing parent area UUID.",
            "incorrect_type": "Provide a parent area UUID or null.",
        },
    )

    class Meta:
        model = Area
        fields = ("id", "parent", "name", "area_type")
        read_only_fields = ("id",)

    def validate_name(self, value):
        parent = self.initial_data.get("parent")
        queryset = Area.objects.filter(name__iexact=value)
        if parent:
            queryset = queryset.filter(parent_id=parent)
        else:
            queryset = queryset.filter(parent__isnull=True)
        if queryset.exists():
            raise serializers.ValidationError(
                "An area with this name already exists at the selected level."
            )
        return value
