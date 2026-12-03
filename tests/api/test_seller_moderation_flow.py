from decimal import Decimal
from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.utils import timezone
from rest_framework.test import APIClient

from apps.auth.sellers.models import SellerApplication, SellerProfile
from apps.categories.models import Category
from apps.listings.models import Listing, ListingStatusHistory
from apps.locations.models import Area
from apps.moderation.models import AuditEvent, Report


def user_with_role(username, role):
    user = get_user_model().objects.create_user(username=username)
    user.groups.add(Group.objects.get(name=role))
    return user


@pytest.mark.django_db
def test_application_approval_report_and_audited_suspension_flow():
    applicant = user_with_role("applicant", "RegisteredUsers")
    moderator = user_with_role("platform-admin", "PlatformAdmins")
    reporter = user_with_role("reporter", "RegisteredUsers")
    applicant_client = APIClient()
    applicant_client.force_authenticate(user=applicant)

    application_response = applicant_client.post(
        "/api/v1/seller-applications/",
        {
            "proposed_display_name": "Fresh Market",
            "seller_type": "business",
            "business_name": "Fresh Market PLC",
            "contact_phone": "+251911111111",
        },
        format="json",
        HTTP_IDEMPOTENCY_KEY="application-applicant-1",
    )
    assert application_response.status_code == 201
    application_id = application_response.data["id"]
    assert application_response.data["status"] == "pending"
    application_replay = applicant_client.post(
        "/api/v1/seller-applications/",
        {
            "proposed_display_name": "Fresh Market",
            "seller_type": "business",
            "business_name": "Fresh Market PLC",
            "contact_phone": "+251911111111",
        },
        format="json",
        HTTP_IDEMPOTENCY_KEY="application-applicant-1",
    )
    assert application_replay.status_code == 201
    assert application_replay.data["id"] == application_id

    assert (
        applicant_client.post(
            f"/api/v1/seller-applications/{application_id}/review/",
            {"decision": "approve", "review_notes": "Verified"},
            format="json",
        ).status_code
        == 403
    )

    moderator_client = APIClient()
    moderator_client.force_authenticate(user=moderator)
    approval_response = moderator_client.post(
        f"/api/v1/seller-applications/{application_id}/review/",
        {"decision": "approve", "review_notes": "Verified seller"},
        format="json",
    )
    assert approval_response.status_code == 200
    assert approval_response.data["status"] == "approved"
    assert applicant.groups.filter(name="ApprovedSellers").exists()
    profile = SellerProfile.objects.get(user=applicant)

    category = Category.objects.create(name="Household", slug="household")
    area = Area.objects.create(name="Addis Ababa", area_type="city")
    listing_response = applicant_client.post(
        "/api/v1/listings/",
        {
            "title": "Useful item",
            "description": "Available now",
            "price": "300.00",
            "quantity_available": "1.000",
            "quantity_unit": "item",
            "latitude": "9.030000",
            "longitude": "38.740000",
            "duration_minutes": 60,
            "category": str(category.pk),
            "area": str(area.pk),
        },
        format="json",
        HTTP_IDEMPOTENCY_KEY="listing-applicant-1",
    )
    assert listing_response.status_code == 201
    listing = Listing.objects.get(pk=listing_response.data["id"])
    assert listing.seller == profile
    assert listing.expires_at == listing.created_at + timedelta(minutes=60)

    reporter_client = APIClient()
    reporter_client.force_authenticate(user=reporter)
    report_response = reporter_client.post(
        "/api/v1/reports/",
        {
            "listing": str(listing.pk),
            "reason": "unsafe",
            "description": "Potentially unsafe item",
        },
        format="json",
        HTTP_IDEMPOTENCY_KEY="report-listing-1",
    )
    assert report_response.status_code == 201
    report = Report.objects.get(pk=report_response.data["id"])
    report_replay = reporter_client.post(
        "/api/v1/reports/",
        {
            "listing": str(listing.pk),
            "reason": "unsafe",
            "description": "Potentially unsafe item",
        },
        format="json",
        HTTP_IDEMPOTENCY_KEY="report-listing-1",
    )
    assert report_replay.status_code == 201
    assert report_replay.data["id"] == str(report.pk)

    review_response = moderator_client.post(
        f"/api/v1/reports/{report.pk}/review/",
        {"decision": "suspend", "review_note": "Safety concern confirmed"},
        format="json",
    )
    assert review_response.status_code == 200
    listing.refresh_from_db()
    report.refresh_from_db()
    assert listing.status == Listing.Status.SUSPENDED
    assert report.status == Report.Status.ACTION_TAKEN
    reporter_report = reporter_client.get(f"/api/v1/reports/{report.pk}/")
    assert reporter_report.status_code == 200
    assert "review_note" not in reporter_report.data
    assert ListingStatusHistory.objects.filter(
        listing=listing,
        new_status=Listing.Status.SUSPENDED,
        changed_by=moderator,
    ).exists()
    assert AuditEvent.objects.filter(
        actor=moderator,
        target_id=listing.pk,
        action="listing.suspended",
    ).exists()
    assert APIClient().get(f"/api/v1/listings/{listing.pk}/").status_code == 404
