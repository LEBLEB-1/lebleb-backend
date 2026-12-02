from django.contrib.auth.models import Group
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.exceptions import NotFound, PermissionDenied

from apps.common.authorization import user_has_any_role
from apps.common.exceptions import Conflict
from apps.common.idempotency import create_idempotently
from apps.moderation.models import AuditEvent

from .models import SellerApplication, SellerProfile
from ..accounts.roles import (
    APPROVED_SELLERS,
    MODERATORS,
    PLATFORM_ADMINS,
    REGISTERED_USERS,
)


@transaction.atomic
def submit_seller_application(applicant, application_data, idempotency_key):
    if not user_has_any_role(applicant, (REGISTERED_USERS,)):
        raise PermissionDenied("A registered-user role is required.")

    def create():
        if SellerProfile.objects.filter(user=applicant).exists():
            raise Conflict("This account already has an approved seller profile.")
        try:
            with transaction.atomic():
                return SellerApplication.objects.create(
                    applicant=applicant,
                    **application_data,
                )
        except IntegrityError as exc:
            raise Conflict(
                "An application is already pending for this account."
            ) from exc

    application, is_new = create_idempotently(
        actor=applicant,
        key=idempotency_key,
        operation="seller_application.create",
        payload=application_data,
        model=SellerApplication,
        create=create,
    )
    if is_new:
        AuditEvent.objects.create(
            actor=applicant,
            action="seller_application.submitted",
            target_type="seller_application",
            target_id=application.pk,
        )
    return application


@transaction.atomic
def review_seller_application(
    application_id,
    reviewer,
    decision,
    review_note="",
):
    if not user_has_any_role(reviewer, (MODERATORS, PLATFORM_ADMINS)):
        raise PermissionDenied("A moderator or platform-admin role is required.")

    try:
        application = (
            SellerApplication.objects.select_for_update()
            .select_related("applicant")
            .get(pk=application_id)
        )
    except SellerApplication.DoesNotExist as exc:
        raise NotFound("Seller application not found.") from exc

    if application.status != SellerApplication.Status.PENDING:
        raise Conflict("Only pending applications can be reviewed.")
    if decision not in ("approve", "reject"):
        raise Conflict("Decision must be approve or reject.")

    if decision == "approve":
        if SellerProfile.objects.filter(user=application.applicant).exists():
            raise Conflict("The applicant already has a seller profile.")
        SellerProfile.objects.create(
            user=application.applicant,
            display_name=application.display_name,
            seller_type=application.seller_type,
            business_name=application.business_name,
            public_phone=application.public_phone,
        )
        approved_sellers = Group.objects.get(name=APPROVED_SELLERS)
        application.applicant.groups.add(approved_sellers)
        application.status = SellerApplication.Status.APPROVED
        action = "seller_application.approved"
    else:
        application.status = SellerApplication.Status.REJECTED
        action = "seller_application.rejected"

    application.reviewed_by = reviewer
    application.reviewed_at = timezone.now()
    application.review_note = review_note
    application.save(
        update_fields=(
            "status",
            "reviewed_by",
            "reviewed_at",
            "review_note",
        )
    )
    AuditEvent.objects.create(
        actor=reviewer,
        action=action,
        target_type="seller_application",
        target_id=application.pk,
        reason=review_note,
    )
    return application
