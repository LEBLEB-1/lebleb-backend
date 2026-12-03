from decimal import Decimal

import pytest
from django.apps import apps
from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.auth.sellers.models import SellerApplication, SellerProfile
from apps.categories.models import Category
from apps.listings.models import Listing, ListingImage, ListingStatusHistory
from apps.locations.models import Area
from apps.moderation.models import Report


def test_gis_is_not_required_for_local_model_checks():
    assert settings.ENABLE_GIS is False
    assert not apps.is_installed("django.contrib.gis")


@pytest.mark.django_db
def test_user_contact_fields_and_unique_phone_number():
    User = get_user_model()
    first = User.objects.create_user(
        username="first-user",
        phone_number="+251911111111",
    )

    assert first.phone_number == "+251911111111"
    assert first.phone_verified_at is None
    assert first.created_at is not None
    assert first.updated_at is not None

    with pytest.raises(IntegrityError), transaction.atomic():
        User.objects.create_user(
            username="second-user",
            phone_number="+251911111111",
        )


@pytest.mark.django_db
def test_diagram_models_create_and_link_through_the_marketplace_flow():
    User = get_user_model()
    applicant = User.objects.create_user(username="seller")
    moderator = User.objects.create_user(username="moderator")
    category = Category.objects.create(name="Produce", slug="produce")
    area = Area.objects.create(name="Addis Ababa", area_type="city")
    application = SellerApplication.objects.create(
        user=applicant,
        proposed_display_name="Fresh Market",
        seller_type="business",
        business_name="Fresh Market PLC",
        contact_phone="+251911111111",
    )
    profile = SellerProfile.objects.create(
        user=applicant,
        display_name=application.proposed_display_name,
        seller_type=application.seller_type,
        business_name=application.business_name,
        public_phone=application.contact_phone,
        approval_status=SellerProfile.ApprovalStatus.APPROVED,
    )
    listing = Listing.objects.create(
        seller=profile,
        category=category,
        area=area,
        title="Tomatoes",
        price=Decimal("100.00"),
        quantity_available=Decimal("5.000"),
        quantity_unit="kg",
        latitude=Decimal("9.030000"),
        longitude=Decimal("38.740000"),
        duration_minutes=60,
        expires_at=timezone.now(),
    )
    image = ListingImage.objects.create(
        listing=listing,
        storage_key="listings/tomatoes.jpg",
        mime_type="image/jpeg",
        file_size=1024,
        is_primary=True,
    )
    status_change = ListingStatusHistory.objects.create(
        listing=listing,
        changed_by=moderator,
        old_status=Listing.Status.DRAFT,
        new_status=Listing.Status.ACTIVE,
        reason="Approved for publication",
    )
    report = Report.objects.create(
        listing=listing,
        reporter=applicant,
        reason="Incorrect details",
    )

    assert application.user == profile.user
    assert listing.seller == profile
    assert image.listing == listing
    assert status_change.listing == listing
    assert report.listing == listing


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("price", Decimal("-0.01")),
        ("quantity_available", Decimal("-0.001")),
    ],
)
def test_listing_rejects_negative_price_and_quantity(field, value):
    User = get_user_model()
    user = User.objects.create_user(username=f"user-{field}")
    profile = SellerProfile.objects.create(
        user=user,
        display_name="Seller",
        seller_type="individual",
        public_phone="+251911111111",
    )
    listing_data = {
        "seller": profile,
        "category": Category.objects.create(name="Food", slug=f"food-{field}"),
        "area": Area.objects.create(name="Area", area_type="city"),
        "title": "Product",
        "price": Decimal("1.00"),
        "quantity_available": Decimal("1.000"),
        "quantity_unit": "unit",
        "latitude": Decimal("9.030000"),
        "longitude": Decimal("38.740000"),
        "duration_minutes": 60,
        "expires_at": timezone.now(),
    }
    listing_data[field] = value

    with pytest.raises(IntegrityError), transaction.atomic():
        Listing.objects.create(**listing_data)
