from unittest.mock import patch

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.db import IntegrityError
from rest_framework.test import APIClient

from apps.auth.sellers.models import SellerApplication, SellerProfile
from apps.locations.models import Area


def user_with_role(username, role):
    user = get_user_model().objects.create_user(username=username)
    user.groups.add(Group.objects.get(name=role))
    return user


def application_payload(**overrides):
    payload = {
        "proposed_display_name": "Aster Produce",
        "seller_type": "individual",
        "business_name": "",
        "contact_phone": "+251911111111",
        "description": "Locally grown produce",
    }
    payload.update(overrides)
    return payload


def client_for(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.mark.django_db
def test_application_submission_is_pending_owned_and_private():
    applicant = user_with_role("lifecycle-applicant", "RegisteredUsers")
    other_user = user_with_role("lifecycle-other", "RegisteredUsers")
    area = Area.objects.create(name="Bole", area_type="district")
    client = client_for(applicant)
    response = client.post(
        "/api/v1/seller-applications/",
        application_payload(
            area=str(area.pk),
            user=str(other_user.pk),
            status="approved",
            reviewed_by=str(other_user.pk),
        ),
        format="json",
        HTTP_IDEMPOTENCY_KEY="lifecycle-submit-1",
    )

    assert response.status_code == 201
    application = SellerApplication.objects.get(pk=response.data["id"])
    assert application.user == applicant
    assert application.status == SellerApplication.Status.PENDING
    assert application.reviewed_by is None
    assert application.area == area
    assert not applicant.groups.filter(name="ApprovedSellers").exists()
    assert "review_notes" not in response.data

    assert client.get("/api/v1/seller-applications/").data["count"] == 1
    own_detail = client.get(
        f"/api/v1/seller-applications/{application.pk}/"
    )
    assert own_detail.status_code == 200
    assert own_detail.data["status"] == "pending"
    private_response = client_for(other_user).get(
        f"/api/v1/seller-applications/{application.pk}/"
    )
    assert private_response.status_code == 404
    assert private_response.data["error"]["code"] == "seller_application_not_found"
    duplicate = client.post(
        "/api/v1/seller-applications/",
        application_payload(),
        format="json",
        HTTP_IDEMPOTENCY_KEY="lifecycle-submit-2",
    )
    assert duplicate.status_code == 409
    assert duplicate.data["error"]["code"] == "pending_application_exists"
    admin = user_with_role("history-admin", "PlatformAdmins")
    assert client_for(admin).get("/api/v1/seller-applications/").data["count"] == 1


@pytest.mark.django_db
def test_guest_and_registered_user_cannot_review_and_admin_can_approve():
    applicant = user_with_role("approval-applicant", "RegisteredUsers")
    admin = user_with_role("approval-admin", "PlatformAdmins")
    application = SellerApplication.objects.create(
        user=applicant,
        **application_payload(),
    )
    approve_payload = {"decision": "approve", "review_notes": "Verified."}

    guest_submission = APIClient().post(
        "/api/v1/seller-applications/",
        application_payload(),
        format="json",
        HTTP_IDEMPOTENCY_KEY="guest-application",
    )
    guest_response = APIClient().post(
        f"/api/v1/seller-applications/{application.pk}/review/",
        approve_payload,
        format="json",
    )
    applicant_response = client_for(applicant).post(
        f"/api/v1/seller-applications/{application.pk}/review/",
        approve_payload,
        format="json",
    )
    assert guest_submission.status_code == 401
    assert guest_response.status_code == 401
    assert guest_response.data["error"]["code"] == "authentication_required"
    assert applicant_response.status_code == 403
    assert applicant_response.data["error"]["code"] == "permission_denied"

    assert not admin.is_superuser
    assert admin.has_perm("sellers.review_seller_application")
    assert admin.has_perm("sellers.approve_seller")
    assert admin.has_perm("sellers.reject_seller")
    assert admin.has_perm("sellers.view_seller_applications")

    response = client_for(admin).post(
        f"/api/v1/seller-applications/{application.pk}/review/",
        approve_payload,
        format="json",
    )
    assert response.status_code == 200
    application.refresh_from_db()
    profile = SellerProfile.objects.get(user=applicant)
    assert application.status == SellerApplication.Status.APPROVED
    assert application.reviewed_by == admin
    assert application.reviewed_at is not None
    assert profile.approval_status == SellerProfile.ApprovalStatus.APPROVED
    assert profile.description == application.description
    assert applicant.groups.filter(name="RegisteredUsers").exists()
    assert applicant.groups.filter(name="ApprovedSellers").exists()
    assert SellerProfile.objects.filter(user=applicant).count() == 1

    repeated = client_for(admin).post(
        f"/api/v1/seller-applications/{application.pk}/review/",
        approve_payload,
        format="json",
    )
    assert repeated.status_code == 409
    assert repeated.data["error"]["code"] == "application_already_reviewed"
    assert SellerProfile.objects.filter(user=applicant).count() == 1


@pytest.mark.django_db
def test_rejection_requires_applicant_facing_reason_and_allows_resubmission():
    applicant = user_with_role("rejection-applicant", "RegisteredUsers")
    admin = user_with_role("rejection-admin", "PlatformAdmins")
    application = SellerApplication.objects.create(
        user=applicant,
        **application_payload(),
    )
    review_url = f"/api/v1/seller-applications/{application.pk}/review/"
    client = client_for(admin)

    missing_reason = client.post(
        review_url,
        {"decision": "reject", "review_notes": "Internal only."},
        format="json",
    )
    assert missing_reason.status_code == 400
    assert missing_reason.data["error"]["code"] == "validation_error"
    assert "rejection_reason" in missing_reason.data["error"]["details"]

    rejected = client.post(
        review_url,
        {
            "decision": "reject",
            "review_notes": "Internal only.",
            "rejection_reason": "Please describe your products more clearly.",
        },
        format="json",
    )
    assert rejected.status_code == 200
    application.refresh_from_db()
    assert application.status == SellerApplication.Status.REJECTED
    assert application.review_notes == "Internal only."
    assert application.rejection_reason
    assert "review_notes" not in rejected.data
    assert rejected.data["rejection_reason"] == application.rejection_reason
    assert applicant.groups.filter(name="RegisteredUsers").exists()
    assert applicant.is_active
    assert not applicant.groups.filter(name="ApprovedSellers").exists()
    assert not SellerProfile.objects.filter(user=applicant).exists()

    resubmitted = client_for(applicant).post(
        "/api/v1/seller-applications/",
        application_payload(proposed_display_name="Aster Produce Updated"),
        format="json",
        HTTP_IDEMPOTENCY_KEY="lifecycle-resubmit-1",
    )
    assert resubmitted.status_code == 201
    assert SellerApplication.objects.filter(user=applicant).count() == 2


@pytest.mark.django_db
def test_public_seller_list_only_returns_approved_profiles():
    for username, state in (
        ("public-approved", SellerProfile.ApprovalStatus.APPROVED),
        ("public-suspended", SellerProfile.ApprovalStatus.SUSPENDED),
        ("public-revoked", SellerProfile.ApprovalStatus.REVOKED),
    ):
        user = get_user_model().objects.create_user(username=username)
        SellerProfile.objects.create(
            user=user,
            display_name=username,
            seller_type="individual",
            public_phone="+251911111111",
            approval_status=state,
        )

    response = APIClient().get("/api/v1/sellers/")

    assert response.status_code == 200
    assert [item["display_name"] for item in response.data["results"]] == [
        "public-approved"
    ]
    assert (
        APIClient()
        .patch(
            f"/api/v1/sellers/{response.data['results'][0]['id']}/",
            {"display_name": "Changed"},
            format="json",
        )
        .status_code
        == 405
    )
    assert set(response.data["results"][0]) == {
        "id",
        "display_name",
        "seller_type",
        "business_name",
        "public_phone",
        "description",
        "area",
        "created_at",
    }


@pytest.mark.django_db
def test_platform_admin_permissions_are_not_assigned_to_moderators():
    moderator = user_with_role("permission-moderator", "Moderators")
    admin = user_with_role("permission-platform-admin", "PlatformAdmins")

    assert not moderator.has_perm("sellers.review_seller_application")
    assert not moderator.has_perm("sellers.approve_seller")
    assert admin.has_perm("sellers.view_seller_applications")


@pytest.mark.django_db
def test_approval_rolls_back_if_seller_profile_creation_fails():
    applicant = user_with_role("rollback-applicant", "RegisteredUsers")
    admin = user_with_role("rollback-admin", "PlatformAdmins")
    application = SellerApplication.objects.create(
        user=applicant,
        **application_payload(),
    )

    with patch(
        "apps.auth.sellers.services.SellerProfile.objects.create",
        side_effect=IntegrityError("simulated database failure"),
    ):
        response = client_for(admin).post(
            f"/api/v1/seller-applications/{application.pk}/review/",
            {"decision": "approve"},
            format="json",
        )

    assert response.status_code == 409
    application.refresh_from_db()
    assert application.status == SellerApplication.Status.PENDING
    assert not SellerProfile.objects.filter(user=applicant).exists()
    assert not applicant.groups.filter(name="ApprovedSellers").exists()
