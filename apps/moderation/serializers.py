from rest_framework import serializers

from apps.common.idempotency import get_idempotency_key
from apps.listings.models import Listing

from .models import AuditEvent, Report
from .services import create_report


class ReportSerializer(serializers.ModelSerializer):
    listing = serializers.PrimaryKeyRelatedField(queryset=Listing.objects.all())
    reporter = serializers.UUIDField(source="reporter_id", read_only=True)

    class Meta:
        model = Report
        fields = (
            "id",
            "listing",
            "reporter",
            "reason",
            "description",
            "status",
            "created_at",
            "reviewed_at",
        )
        read_only_fields = ("id", "reporter", "status", "created_at", "reviewed_at")

    def create(self, validated_data):
        return create_report(
            reporter=self.context["request"].user,
            idempotency_key=get_idempotency_key(self.context["request"]),
            **validated_data,
        )


class ReportModerationSerializer(ReportSerializer):
    reviewed_by = serializers.UUIDField(source="reviewed_by_id", read_only=True)
    review_note = serializers.CharField(read_only=True)

    class Meta(ReportSerializer.Meta):
        fields = ReportSerializer.Meta.fields + ("reviewed_by", "review_note")


class ReviewReportSerializer(serializers.Serializer):
    decision = serializers.ChoiceField(choices=("suspend", "dismiss"))
    review_note = serializers.CharField(max_length=2000, allow_blank=False)


class AuditEventSerializer(serializers.ModelSerializer):
    actor = serializers.UUIDField(source="actor_id", read_only=True)

    class Meta:
        model = AuditEvent
        fields = (
            "id",
            "actor",
            "action",
            "target_type",
            "target_id",
            "reason",
            "occurred_at",
        )
        read_only_fields = fields
