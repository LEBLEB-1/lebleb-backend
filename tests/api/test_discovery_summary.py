from datetime import timedelta
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.test import APIClient

from apps.auth.sellers.models import SellerProfile
from apps.categories.models import Category
from apps.listings.models import Listing
from apps.locations.models import Area


@pytest.mark.django_db
def test_discovery_summary_combines_categories_and_public_listing_page():
    seller = get_user_model().objects.create_user(username="discovery-seller")
    profile = SellerProfile.objects.create(
        user=seller,
        display_name="Discovery Seller",
        seller_type="individual",
        public_phone="+251911111111",
        approval_status=SellerProfile.ApprovalStatus.APPROVED,
    )
    category = Category.objects.create(name="Produce", slug="produce")
    inactive_category = Category.objects.create(
        name="Inactive",
        slug="inactive",
        is_active=False,
    )
    area = Area.objects.create(name="Bole", area_type="district")
    now = timezone.now()
    public_listing = Listing.objects.create(
        seller=profile,
        category=category,
        area=area,
        title="Fresh tomatoes",
        description="Local produce",
        price=Decimal("10.00"),
        quantity_available=Decimal("2.000"),
        quantity_unit="kg",
        latitude=Decimal("9.030000"),
        longitude=Decimal("38.740000"),
        duration_minutes=60,
        status=Listing.Status.ACTIVE,
        created_at=now,
        expires_at=now + timedelta(hours=1),
    )
    Listing.objects.create(
        seller=profile,
        category=inactive_category,
        area=area,
        title="Expired potatoes",
        price=Decimal("5.00"),
        quantity_available=Decimal("1.000"),
        quantity_unit="kg",
        latitude=Decimal("9.030000"),
        longitude=Decimal("38.740000"),
        duration_minutes=60,
        status=Listing.Status.ACTIVE,
        created_at=now - timedelta(hours=2),
        expires_at=now - timedelta(hours=1),
    )

    response = APIClient().get(
        "/api/v1/discovery/summary/",
        {"area": str(area.pk), "category": str(category.pk), "page_size": 5},
    )

    assert response.status_code == 200
    assert [item["name"] for item in response.data["categories"]] == ["Produce"]
    assert response.data["listings"]["count"] == 1
    assert response.data["listings"]["results"][0]["id"] == str(public_listing.pk)
    assert response.data["listings"]["results"][0]["latitude"] != "9.030000"


@pytest.mark.django_db
def test_discovery_summary_uses_bounded_page_size_and_validates_filters():
    client = APIClient()
    seller = get_user_model().objects.create_user(username="page-size-seller")
    profile = SellerProfile.objects.create(
        user=seller,
        display_name="Page Size Seller",
        seller_type="individual",
        public_phone="+251911111111",
        approval_status=SellerProfile.ApprovalStatus.APPROVED,
    )
    category = Category.objects.create(name="Produce", slug="page-size-produce")
    area = Area.objects.create(name="Kirkos", area_type="district")
    now = timezone.now()
    Listing.objects.bulk_create(
        [
            Listing(
                seller=profile,
                category=category,
                area=area,
                title=f"Produce {index}",
                price=Decimal("1.00"),
                quantity_available=Decimal("1.000"),
                quantity_unit="kg",
                latitude=Decimal("9.030000"),
                longitude=Decimal("38.740000"),
                duration_minutes=60,
                status=Listing.Status.ACTIVE,
                created_at=now,
                expires_at=now + timedelta(hours=1),
            )
            for index in range(101)
        ]
    )

    response = client.get(
        "/api/v1/discovery/summary/",
        {"page_size": 1000, "category": "not-a-uuid"},
    )
    assert response.status_code == 400

    valid_response = client.get(
        "/api/v1/discovery/summary/",
        {"page_size": 1000},
    )
    assert valid_response.status_code == 200
    assert valid_response.data["listings"]["count"] == 101
    assert len(valid_response.data["listings"]["results"]) == 100
    assert valid_response.data["listings"]["next"] is not None
