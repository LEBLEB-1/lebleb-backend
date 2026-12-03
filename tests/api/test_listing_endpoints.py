from datetime import timedelta
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.utils import timezone
from rest_framework.test import APIClient

from apps.auth.sellers.models import SellerProfile
from apps.categories.models import Category
from apps.listings.models import Listing
from apps.locations.models import Area


def create_seller(username):
    user = get_user_model().objects.create_user(username=username)
    user.groups.add(Group.objects.get(name="ApprovedSellers"))
    profile = SellerProfile.objects.create(
        user=user,
        display_name=username,
        seller_type="individual",
        public_phone="+251911111111",
        approval_status=SellerProfile.ApprovalStatus.APPROVED,
    )
    return user, profile


def listing_payload(category, area):
    return {
        "title": "Tomatoes",
        "description": "Fresh produce",
        "price": "120.00",
        "quantity_available": "5.000",
        "quantity_unit": "kg",
        "latitude": "9.030000",
        "longitude": "38.740000",
        "location_details": "Near Bole Medhanialem",
        "duration_minutes": 60,
        "category": str(category.pk),
        "area": str(area.pk),
    }


@pytest.mark.django_db
def test_public_discovery_and_owner_listing_lifecycle():
    seller, profile = create_seller("listing-owner")
    category = Category.objects.create(name="Produce", slug="produce")
    area = Area.objects.create(name="Addis Ababa", area_type="city")
    active_listing = Listing.objects.create(
        seller=profile,
        category=category,
        area=area,
        title="Public tomatoes",
        price=Decimal("10.00"),
        quantity_available=Decimal("2.000"),
        quantity_unit="kg",
        latitude=Decimal("9.030000"),
        longitude=Decimal("38.740000"),
        duration_minutes=60,
        status=Listing.Status.ACTIVE,
        created_at=timezone.now(),
        expires_at=timezone.now() + timedelta(hours=1),
    )
    Listing.objects.create(
        seller=profile,
        category=category,
        area=area,
        title="Expired tomatoes",
        price=Decimal("10.00"),
        quantity_available=Decimal("2.000"),
        quantity_unit="kg",
        latitude=Decimal("9.030000"),
        longitude=Decimal("38.740000"),
        duration_minutes=60,
        status=Listing.Status.ACTIVE,
        created_at=timezone.now() - timedelta(hours=2),
        expires_at=timezone.now() - timedelta(hours=1),
    )
    guest = APIClient()

    browse_response = guest.get("/api/v1/listings/")
    assert browse_response.status_code == 200
    assert [item["title"] for item in browse_response.data["results"]] == [
        "Public tomatoes"
    ]
    assert browse_response.data["results"][0]["seller"]["public_phone"] == (
        "+251911111111"
    )
    assert browse_response.data["results"][0]["latitude"] != "9.030000"

    owner_client = APIClient()
    owner_client.force_authenticate(user=seller)
    create_response = owner_client.post(
        "/api/v1/listings/",
        listing_payload(category, area),
        format="json",
        HTTP_IDEMPOTENCY_KEY="create-tomatoes-1",
    )
    assert create_response.status_code == 201
    assert create_response.data["location_details"] == "Near Bole Medhanialem"
    created = Listing.objects.get(pk=create_response.data["id"])
    assert created.status == Listing.Status.ACTIVE
    assert created.expires_at == created.created_at + timedelta(minutes=60)

    replay_response = owner_client.post(
        "/api/v1/listings/",
        listing_payload(category, area),
        format="json",
        HTTP_IDEMPOTENCY_KEY="create-tomatoes-1",
    )
    assert replay_response.status_code == 201
    assert replay_response.data["id"] == create_response.data["id"]
    assert Listing.objects.filter(seller=profile, title="Tomatoes").count() == 1

    conflict_payload = listing_payload(category, area)
    conflict_payload["title"] = "Different request"
    conflict_response = owner_client.post(
        "/api/v1/listings/",
        conflict_payload,
        format="json",
        HTTP_IDEMPOTENCY_KEY="create-tomatoes-1",
    )
    assert conflict_response.status_code == 409

    update_response = owner_client.patch(
        f"/api/v1/listings/{created.pk}/",
        {"title": "Updated tomatoes"},
        format="json",
    )
    assert update_response.status_code == 200
    assert update_response.data["title"] == "Updated tomatoes"

    other_seller, _ = create_seller("other-owner")
    other_client = APIClient()
    other_client.force_authenticate(user=other_seller)
    assert (
        other_client.patch(
            f"/api/v1/listings/{created.pk}/",
            {"title": "Not yours"},
            format="json",
        ).status_code
        == 404
    )

    sold_response = owner_client.post(
        f"/api/v1/listings/{created.pk}/mark-sold/",
        {},
        format="json",
    )
    assert sold_response.status_code == 200
    created.refresh_from_db()
    assert created.status == Listing.Status.SOLD
    assert created.sold_at is not None
    assert guest.get(f"/api/v1/listings/{created.pk}/").status_code == 404


@pytest.mark.django_db
def test_registered_user_cannot_create_a_listing():
    user = get_user_model().objects.create_user(username="regular-user")
    user.groups.add(Group.objects.get(name="RegisteredUsers"))
    category = Category.objects.create(name="Food", slug="food")
    area = Area.objects.create(name="Bole", area_type="district")
    client = APIClient()
    client.force_authenticate(user=user)

    response = client.post(
        "/api/v1/listings/",
        listing_payload(category, area),
        format="json",
        HTTP_IDEMPOTENCY_KEY="regular-user-listing",
    )

    assert response.status_code == 403
    assert response.data["error"]["code"] == "permission_denied"
    assert "approved sellers" in response.data["error"]["message"]


@pytest.mark.django_db
def test_listing_create_returns_clear_error_for_unknown_area():
    seller, _ = create_seller("unknown-area-seller")
    category = Category.objects.create(name="Produce", slug="unknown-area-produce")
    client = APIClient()
    client.force_authenticate(user=seller)
    payload = listing_payload(category, Area.objects.create(
        name="Temporary",
        area_type="district",
    ))
    payload["area"] = "ec55f2a4-83d9-4ad3-aa11-1faacc0982d1"

    response = client.post(
        "/api/v1/listings/",
        payload,
        format="json",
        HTTP_IDEMPOTENCY_KEY="unknown-area-listing",
    )

    assert response.status_code == 400
    assert response.data["error"]["code"] == "validation_error"
    assert response.data["error"]["details"]["area"][0] == (
        "Choose an existing area UUID from GET /api/v1/areas/."
    )


@pytest.mark.django_db
def test_owner_cannot_change_listing_after_expiry_time():
    seller, profile = create_seller("expired-owner")
    category = Category.objects.create(name="Tools", slug="tools")
    area = Area.objects.create(name="Kirkos", area_type="district")
    listing = Listing.objects.create(
        seller=profile,
        category=category,
        area=area,
        title="Expired item",
        price=Decimal("10.00"),
        quantity_available=Decimal("1.000"),
        quantity_unit="item",
        latitude=Decimal("9.030000"),
        longitude=Decimal("38.740000"),
        duration_minutes=60,
        status=Listing.Status.ACTIVE,
        created_at=timezone.now() - timedelta(hours=2),
        expires_at=timezone.now() - timedelta(seconds=1),
    )
    client = APIClient()
    client.force_authenticate(user=seller)

    response = client.patch(
        f"/api/v1/listings/{listing.pk}/",
        {"title": "Renewed item"},
        format="json",
    )

    assert response.status_code == 409
    listing.refresh_from_db()
    assert listing.title == "Expired item"
