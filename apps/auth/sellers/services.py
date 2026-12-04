from django.contrib.auth.models import Group
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError

from apps.common.authorization import user_has_any_role
from apps.common.exceptions import Conflict
from apps.common.idempotency import create_idempotently
from apps.moderation.models import AuditEvent

from .models import SellerApplication, SellerProfile
from ..accounts.roles import APPROVED_SELLERS, REGISTERED_USERS


@transaction.atomic
def submit_seller_application(applicant, application_data, idempotency_key):
    if not user_has_any_role(applicant, (REGISTERED_USERS,)):
        raise PermissionDenied(
            "Apply for seller approval using a RegisteredUsers account."
        )

    def create():
        if SellerProfile.objects.filter(user=applicant).exists():
            raise Conflict(
                "Your account already has a seller profile.",
                code="seller_profile_already_exists",
            )
        try:
            with transaction.atomic():
                return SellerApplication.objects.create(
                    user=applicant,
                    **application_data,
                )
        except IntegrityError as exc:
            raise Conflict(
                "You already have a pending seller application. Wait for its "
                "decision before applying again.",
                code="pending_application_exists",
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
    review_notes="",
    rejection_reason="",
):
    try:
        application = (
            SellerApplication.objects.select_for_update()
            .select_related("user")
            .get(pk=application_id)
        )
    except SellerApplication.DoesNotExist as exc:
        raise NotFound(
            "No seller application exists with the requested ID.",
            code="seller_application_not_found",
        ) from exc

    if reviewer.pk == application.user_id and not reviewer.is_superuser:
        raise PermissionDenied("You cannot review your own seller application.")
    if application.status != SellerApplication.Status.PENDING:
        raise Conflict(
            "This application has already been reviewed and cannot be changed.",
            code="application_already_reviewed",
        )
    if decision not in ("approve", "reject"):
        raise ValidationError(
            {"decision": "Choose either 'approve' or 'reject'."}
        )
    if decision == "reject" and not rejection_reason.strip():
        raise ValidationError(
            {"rejection_reason": "A clear reason is required when rejecting."}
        )
    if not reviewer.is_superuser and not reviewer.has_perm(
        "sellers.review_seller_application"
    ):
        raise PermissionDenied(
            "Your account cannot access seller application reviews."
        )
    permission_codename = (
        "approve_seller" if decision == "approve" else "reject_seller"
    )
    if not reviewer.is_superuser and not reviewer.has_perm(
        f"sellers.{permission_codename}"
    ):
        raise PermissionDenied(
            "Your account does not have permission to approve or reject "
            "seller applications."
        )

    if decision == "approve":
        if SellerProfile.objects.filter(user=application.user).exists():
            raise Conflict(
                "This applicant already has a seller profile.",
                code="seller_profile_already_exists",
            )
        try:
            with transaction.atomic():
                SellerProfile.objects.create(
                    user=application.user,
                    display_name=application.proposed_display_name,
                    seller_type=application.seller_type,
                    business_name=application.business_name,
                    public_phone=application.contact_phone,
                    description=application.description,
                    area=application.area,
                    approval_status=SellerProfile.ApprovalStatus.APPROVED,
                )
        except IntegrityError as exc:
            raise Conflict(
                "A seller profile already exists for this applicant.",
                code="seller_profile_already_exists",
            ) from exc
        approved_sellers = Group.objects.get(name=APPROVED_SELLERS)
        registered_users = Group.objects.get(name=REGISTERED_USERS)
        application.user.groups.add(approved_sellers, registered_users)
        application.status = SellerApplication.Status.APPROVED
        action = "seller_application.approved"
    else:
        application.status = SellerApplication.Status.REJECTED
        action = "seller_application.rejected"

    application.reviewed_by = reviewer
    application.reviewed_at = timezone.now()
    application.review_notes = review_notes
    application.rejection_reason = rejection_reason if decision == "reject" else ""
    application.save(
        update_fields=(
            "status",
            "reviewed_by",
            "reviewed_at",
            "review_notes",
            "rejection_reason",
            "updated_at",
        )
    )
    AuditEvent.objects.create(
        actor=reviewer,
        action=action,
        target_type="seller_application",
        target_id=application.pk,
        reason=rejection_reason if decision == "reject" else review_notes,
    )
    return application


@transaction.atomic
def change_seller_profile_status(profile_id, actor, target_status, reason):
    try:
        profile = SellerProfile.objects.select_for_update().get(pk=profile_id)
    except SellerProfile.DoesNotExist as exc:
        raise NotFound("Seller profile not found.", code="seller_not_found") from exc

    if target_status == SellerProfile.ApprovalStatus.SUSPENDED:
        if profile.approval_status != SellerProfile.ApprovalStatus.APPROVED:
            raise Conflict("Only approved sellers can be suspended.")
        action = "seller.suspended"
    elif target_status == SellerProfile.ApprovalStatus.APPROVED:
        if profile.approval_status != SellerProfile.ApprovalStatus.SUSPENDED:
            raise Conflict("Only suspended sellers can be reinstated.")
        action = "seller.reinstated"
    else:
        raise ValueError(f"Unsupported seller status: {target_status}")

    profile.approval_status = target_status
    profile.save(update_fields=("approval_status", "updated_at"))
    AuditEvent.objects.create(
        actor=actor,
        action=action,
        target_type="seller_profile",
        target_id=profile.pk,
        reason=reason,
    )
    return profile
