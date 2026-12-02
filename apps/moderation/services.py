from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.exceptions import NotFound, PermissionDenied

from apps.auth.accounts.roles import MODERATORS, PLATFORM_ADMINS, REGISTERED_USERS
from apps.common.authorization import user_has_any_role
from apps.common.exceptions import Conflict
from apps.common.idempotency import create_idempotently
from apps.listings.models import Listing, ListingStatusHistory

from .models import AuditEvent, Report


@transaction.atomic
def create_report(
    reporter,
    listing,
    reason,
    idempotency_key,
    description="",
):
    if not user_has_any_role(reporter, (REGISTERED_USERS,)):
        raise PermissionDenied("A registered-user role is required to report.")

    def create():
        try:
            with transaction.atomic():
                return Report.objects.create(
                    reporter=reporter,
                    listing=listing,
                    reason=reason,
                    description=description,
                )
        except IntegrityError as exc:
            raise Conflict(
                "A pending report already exists for this listing."
            ) from exc

    report, is_new = create_idempotently(
        actor=reporter,
        key=idempotency_key,
        operation="report.create",
        payload={
            "listing": listing.pk,
            "reason": reason,
            "description": description,
        },
        model=Report,
        create=create,
    )
    if is_new:
        AuditEvent.objects.create(
            actor=reporter,
            action="report.submitted",
            target_type="report",
            target_id=report.pk,
        )
    return report


@transaction.atomic
def review_report(report_id, reviewer, decision, review_note):
    if not user_has_any_role(reviewer, (MODERATORS, PLATFORM_ADMINS)):
        raise PermissionDenied("A moderator or platform-admin role is required.")
    try:
        report = (
            Report.objects.select_for_update()
            .select_related("listing")
            .get(pk=report_id)
        )
    except Report.DoesNotExist as exc:
        raise NotFound("Report not found.") from exc

    if report.status != Report.Status.PENDING:
        raise Conflict("Only pending reports can be reviewed.")
    if decision not in ("suspend", "dismiss"):
        raise Conflict("Decision must be suspend or dismiss.")

    if decision == "suspend":
        listing = Listing.objects.select_for_update().get(pk=report.listing_id)
        if listing.status != Listing.Status.ACTIVE:
            raise Conflict("Only active listings can be suspended.")
        old_status = listing.status
        listing.status = Listing.Status.SUSPENDED
        listing.save(update_fields=["status"])
        ListingStatusHistory.objects.create(
            listing=listing,
            changed_by=reviewer,
            old_status=old_status,
            new_status=Listing.Status.SUSPENDED,
            reason=review_note,
        )
        report.status = Report.Status.ACTION_TAKEN
        AuditEvent.objects.create(
            actor=reviewer,
            action="listing.suspended",
            target_type="listing",
            target_id=listing.pk,
            reason=review_note,
        )
    else:
        report.status = Report.Status.DISMISSED

    report.reviewed_by = reviewer
    report.reviewed_at = timezone.now()
    report.review_note = review_note
    report.save(
        update_fields=(
            "status",
            "reviewed_by",
            "reviewed_at",
            "review_note",
        )
    )
    AuditEvent.objects.create(
        actor=reviewer,
        action=f"report.{report.status}",
        target_type="report",
        target_id=report.pk,
        reason=review_note,
    )
    return report
