from datetime import timedelta

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import NotFound, PermissionDenied

from apps.auth.accounts.roles import APPROVED_SELLERS
from apps.auth.sellers.models import SellerProfile
from apps.common.authorization import user_has_any_role
from apps.common.exceptions import Conflict
from apps.common.idempotency import create_idempotently
from apps.moderation.models import AuditEvent

from .models import Listing, ListingStatusHistory


@transaction.atomic
def create_listing(seller_user, listing_data, idempotency_key):
    if not user_has_any_role(seller_user, (APPROVED_SELLERS,)):
        raise PermissionDenied("An approved-seller role is required.")

    def create():
        seller = SellerProfile.objects.filter(user=seller_user).first()
        if (
            seller is None
            or seller.approval_status != SellerProfile.ApprovalStatus.APPROVED
        ):
            raise PermissionDenied(
                "An active approved seller profile is required."
            )

        created_at = timezone.now()
        duration = timedelta(minutes=listing_data["duration_minutes"])
        listing = Listing.objects.create(
            seller=seller,
            status=Listing.Status.ACTIVE,
            created_at=created_at,
            expires_at=created_at + duration,
            **listing_data,
        )
        _record_status_change(
            listing,
            seller_user,
            old_status="",
            new_status=Listing.Status.ACTIVE,
            reason="Listing published",
        )
        return listing

    listing, is_new = create_idempotently(
        actor=seller_user,
        key=idempotency_key,
        operation="listing.create",
        payload=listing_data,
        model=Listing,
        create=create,
    )
    if is_new:
        AuditEvent.objects.create(
            actor=seller_user,
            action="listing.created",
            target_type="listing",
            target_id=listing.pk,
        )
    return listing


@transaction.atomic
def update_listing(listing_id, actor, changes):
    _require_approved_seller(actor)
    listing = _get_locked_listing(listing_id)
    _require_owner(listing, actor)
    _require_active(listing)

    for field, value in changes.items():
        setattr(listing, field, value)
    if changes:
        listing.save(update_fields=tuple(changes))
        AuditEvent.objects.create(
            actor=actor,
            action="listing.updated",
            target_type="listing",
            target_id=listing.pk,
        )
    return listing


@transaction.atomic
def mark_listing_sold(listing_id, actor):
    return _transition_owned_listing(
        listing_id,
        actor,
        target_status=Listing.Status.SOLD,
        action="listing.marked_sold",
        reason="Marked sold by seller",
        sold=True,
    )


@transaction.atomic
def withdraw_listing(listing_id, actor):
    return _transition_owned_listing(
        listing_id,
        actor,
        target_status=Listing.Status.REMOVED,
        action="listing.withdrawn",
        reason="Withdrawn by seller",
    )


@transaction.atomic
def expire_due_listings(batch_size=500):
    if batch_size < 1 or batch_size > 5000:
        raise ValueError("batch_size must be between 1 and 5000.")

    now = timezone.now()
    listings = list(
        Listing.objects.select_for_update(skip_locked=True)
        .filter(status=Listing.Status.ACTIVE, expires_at__lte=now)
        .order_by("expires_at")[:batch_size]
    )
    for listing in listings:
        listing.status = Listing.Status.EXPIRED

    Listing.objects.bulk_update(listings, ["status"])
    ListingStatusHistory.objects.bulk_create(
        [
            ListingStatusHistory(
                listing=listing,
                old_status=Listing.Status.ACTIVE,
                new_status=Listing.Status.EXPIRED,
                reason="Listing duration elapsed",
            )
            for listing in listings
        ]
    )
    AuditEvent.objects.bulk_create(
        [
            AuditEvent(
                action="listing.expired",
                target_type="listing",
                target_id=listing.pk,
                reason="Listing duration elapsed",
            )
            for listing in listings
        ]
    )
    return len(listings)


def _transition_owned_listing(
    listing_id,
    actor,
    target_status,
    action,
    reason,
    sold=False,
):
    _require_approved_seller(actor)
    listing = _get_locked_listing(listing_id)
    _require_owner(listing, actor)
    _require_active(listing)

    old_status = listing.status
    listing.status = target_status
    update_fields = ["status"]
    if sold:
        listing.sold_at = timezone.now()
        update_fields.append("sold_at")
    listing.save(update_fields=update_fields)
    _record_status_change(
        listing,
        actor,
        old_status=old_status,
        new_status=target_status,
        reason=reason,
    )
    AuditEvent.objects.create(
        actor=actor,
        action=action,
        target_type="listing",
        target_id=listing.pk,
        reason=reason,
    )
    return listing


def _get_locked_listing(listing_id):
    try:
        return (
            Listing.objects.select_for_update()
            .select_related("seller", "category")
            .get(pk=listing_id)
        )
    except Listing.DoesNotExist as exc:
        raise NotFound("Listing not found.") from exc


def _require_approved_seller(actor):
    if not user_has_any_role(actor, (APPROVED_SELLERS,)):
        raise PermissionDenied("An approved-seller role is required.")
    if not SellerProfile.objects.filter(
        user=actor,
        approval_status=SellerProfile.ApprovalStatus.APPROVED,
    ).exists():
        raise PermissionDenied("An active approved seller profile is required.")


def _require_owner(listing, actor):
    if listing.seller.user_id != actor.pk:
        raise PermissionDenied("Only the listing owner can perform this action.")


def _require_active(listing):
    if (
        listing.status != Listing.Status.ACTIVE
        or listing.expires_at <= timezone.now()
    ):
        raise Conflict("Only active, unexpired listings can be changed.")


def _record_status_change(listing, actor, old_status, new_status, reason):
    ListingStatusHistory.objects.create(
        listing=listing,
        changed_by=actor,
        old_status=old_status,
        new_status=new_status,
        reason=reason,
    )
