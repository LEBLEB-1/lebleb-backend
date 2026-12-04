from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.utils import timezone
from rest_framework.test import APIClient

from apps.auth.sellers.models import SellerProfile
from apps.categories.models import Category
from apps.listings.models import Listing
from apps.moderation.models import AuditEvent


def user_with_role(username, role):
    user = get_user_model().objects.create_user(username=username)
    user.groups.add(Group.objects.get(name=role))
    return user


def client_for(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.mark.django_db
def test_admin_manages_users_but_only_owner_assigns_privileged_roles():
    User = get_user_model()
    owner = User.objects.create_superuser(
        username="management-owner",
        password="Secure-Password-483!",
    )
    admin = user_with_role("management-admin", "PlatformAdmins")
    moderator = user_with_role("management-moderator", "Moderators")
    registered_user = user_with_role("management-registered", "RegisteredUsers")

    admin_client = client_for(admin)
    assert admin_client.get("/api/v1/management/users/").status_code == 200

    deactivated = admin_client.patch(
        f"/api/v1/management/users/{registered_user.pk}/status/",
        {"is_active": False, "reason": "Repeated policy violations."},
        format="json",
    )
    assert deactivated.status_code == 200
    registered_user.refresh_from_db()
    assert not registered_user.is_active
    assert AuditEvent.objects.filter(
        actor=admin,
        target_type="user",
        target_id=registered_user.pk,
        action="user.deactivated",
    ).exists()

    protected_user = admin_client.patch(
        f"/api/v1/management/users/{moderator.pk}/status/",
        {"is_active": False, "reason": "Attempt to manage a privileged account."},
        format="json",
    )
    assert protected_user.status_code == 403

    admin_role_change = admin_client.post(
        f"/api/v1/management/users/{registered_user.pk}/roles/",
        {
            "role": "PlatformAdmins",
            "action": "grant",
            "reason": "Not allowed for administrators.",
        },
        format="json",
    )
    assert admin_role_change.status_code == 403

    granted = client_for(owner).post(
        f"/api/v1/management/users/{registered_user.pk}/roles/",
        {
            "role": "Moderators",
            "action": "grant",
            "reason": "Approved by the Platform Owner.",
        },
        format="json",
    )
    assert granted.status_code == 200
    registered_user.refresh_from_db()
    assert registered_user.groups.filter(name="Moderators").exists()
    assert AuditEvent.objects.filter(
        actor=owner,
        target_type="user",
        target_id=registered_user.pk,
        action="user.role.granted",
    ).exists()

    assert client_for(moderator).get("/api/v1/management/users/").status_code == 403


@pytest.mark.django_db
def test_admin_can_suspend_and_reinstate_seller_without_role_granting():
    seller = user_with_role("managed-seller", "ApprovedSellers")
    profile = SellerProfile.objects.create(
        user=seller,
        display_name="Managed Seller",
        seller_type="individual",
        public_phone="+251911111111",
        approval_status=SellerProfile.ApprovalStatus.APPROVED,
    )
    category = Category.objects.create(name="Produce", slug="managed-produce")
    listing = Listing.objects.create(
        seller=profile,
        category=category,
        title="Fresh tomatoes",
        price="20.00",
        quantity_available="2.000",
        quantity_unit="kg",
        location_details="At the central market",
        duration_minutes=60,
        status=Listing.Status.ACTIVE,
        expires_at=timezone.now() + timedelta(hours=1),
    )
    admin = user_with_role("seller-management-admin", "PlatformAdmins")
    admin_client = client_for(admin)
    listing_url = f"/api/v1/listings/{listing.pk}/"
    seller_url = f"/api/v1/sellers/{profile.pk}/"

    assert APIClient().get(listing_url).status_code == 200
    assert APIClient().get(seller_url).status_code == 200

    suspended = admin_client.post(
        f"/api/v1/management/sellers/{profile.pk}/suspend/",
        {"reason": "Seller verification requires follow-up."},
        format="json",
    )
    assert suspended.status_code == 200
    profile.refresh_from_db()
    assert profile.approval_status == SellerProfile.ApprovalStatus.SUSPENDED
    assert seller.groups.filter(name="ApprovedSellers").exists()
    assert APIClient().get(listing_url).status_code == 404
    assert APIClient().get(seller_url).status_code == 404
    assert (
        client_for(seller)
        .post(
            "/api/v1/listings/",
            {
                "title": "Another item",
                "price": "10.00",
                "quantity_available": "1.000",
                "quantity_unit": "item",
                "location_details": "At the central market",
                "duration_minutes": 60,
                "category": str(category.pk),
            },
            format="json",
            HTTP_IDEMPOTENCY_KEY="suspended-seller-listing",
        )
        .status_code
        == 403
    )

    reinstated = admin_client.post(
        f"/api/v1/management/sellers/{profile.pk}/reinstate/",
        {"reason": "Verification completed."},
        format="json",
    )
    assert reinstated.status_code == 200
    profile.refresh_from_db()
    assert profile.approval_status == SellerProfile.ApprovalStatus.APPROVED
    assert APIClient().get(listing_url).status_code == 200
    assert APIClient().get(seller_url).status_code == 200
    assert AuditEvent.objects.filter(
        actor=admin,
        target_id=profile.pk,
        action__in=("seller.suspended", "seller.reinstated"),
    ).count() == 2
