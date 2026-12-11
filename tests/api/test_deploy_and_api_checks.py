import os
import subprocess
import sys
from io import StringIO

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management import call_command
from rest_framework.test import APIClient

from apps.categories.models import Category
from apps.locations.models import Area


PASSWORD = "Strong-Deploy-Check-Password-99!"


@pytest.mark.django_db
def test_openapi_schema_and_docs_endpoints_render_cleanly():
    client = APIClient()

    schema_resp = client.get("/api/schema/")
    assert schema_resp.status_code == 200

    docs_resp = client.get("/api/docs/")
    assert docs_resp.status_code == 200

    redoc_resp = client.get("/api/redoc/")
    assert redoc_resp.status_code == 200

    out = StringIO()
    err = StringIO()
    call_command(
        "spectacular",
        "--validate",
        "--fail-on-warn",
        stdout=out,
        stderr=err,
    )


@pytest.mark.django_db
def test_public_endpoints_accessible_and_protected_endpoints_require_auth():
    guest = APIClient()

    for path in (
        "/api/v1/health/",
        "/api/v1/categories/",
        "/api/v1/areas/",
        "/api/v1/sellers/",
        "/api/v1/listings/",
        "/api/v1/discovery/summary/",
    ):
        resp = guest.get(path)
        assert resp.status_code == 200, f"Expected 200 for {path}, got {resp.status_code}"

    for path in (
        "/api/v1/auth/me/",
        "/api/v1/seller-applications/",
        "/api/v1/reports/",
        "/api/v1/management/users/",
        "/api/v1/management/sellers/",
        "/api/v1/moderation/audit-events/",
    ):
        resp = guest.get(path)
        assert resp.status_code == 401, f"Expected 401 for {path}, got {resp.status_code}"


@pytest.mark.django_db
def test_idempotency_key_required_and_replay_safe_across_mutations():
    User = get_user_model()
    user = User.objects.create_user(username="idem-user", password=PASSWORD)
    user.groups.add(Group.objects.get(name="RegisteredUsers"))
    area = Area.objects.create(name="Bole", area_type="subcity")

    client = APIClient()
    client.force_authenticate(user=user)

    payload = {
        "proposed_display_name": "Bole Roasters",
        "seller_type": "business",
        "business_name": "Bole Coffee PLC",
        "contact_phone": "+251911223344",
        "description": "Fresh roasted Ethiopian coffee.",
        "area": str(area.pk),
    }

    missing_key_resp = client.post(
        "/api/v1/seller-applications/",
        payload,
        format="json",
    )
    assert missing_key_resp.status_code == 400

    first_resp = client.post(
        "/api/v1/seller-applications/",
        payload,
        format="json",
        HTTP_IDEMPOTENCY_KEY="idem-app-key-1",
    )
    assert first_resp.status_code == 201

    replay_resp = client.post(
        "/api/v1/seller-applications/",
        payload,
        format="json",
        HTTP_IDEMPOTENCY_KEY="idem-app-key-1",
    )
    assert replay_resp.status_code == 201
    assert replay_resp.data["id"] == first_resp.data["id"]

    conflict_payload = {**payload, "proposed_display_name": "Changed Store"}
    conflict_resp = client.post(
        "/api/v1/seller-applications/",
        conflict_payload,
        format="json",
        HTTP_IDEMPOTENCY_KEY="idem-app-key-1",
    )
    assert conflict_resp.status_code == 409


@pytest.mark.django_db
def test_end_to_end_mobile_buyer_to_approved_seller_listing_flow():
    User = get_user_model()
    admin = User.objects.create_user(username="flow-admin", password=PASSWORD)
    admin.groups.add(Group.objects.get(name="PlatformAdmins"))
    category = Category.objects.create(name="Coffee & Spices", slug="coffee-spices")
    area = Area.objects.create(name="Bole", area_type="subcity")

    # 1. User registers and signs in
    mobile = APIClient()
    reg_resp = mobile.post(
        "/api/v1/auth/register/",
        {"username": "new-seller", "password": PASSWORD, "first_name": "Abebe"},
        format="json",
    )
    assert reg_resp.status_code == 201

    login_resp = mobile.post(
        "/api/v1/auth/login/",
        {"username": "new-seller", "password": PASSWORD},
        format="json",
    )
    assert login_resp.status_code == 200
    mobile.credentials(HTTP_AUTHORIZATION=f"Bearer {login_resp.data['access']}")

    # 2. Submits seller application
    app_resp = mobile.post(
        "/api/v1/seller-applications/",
        {
            "proposed_display_name": "Abebe Coffee",
            "seller_type": "business",
            "business_name": "Abebe Coffee PLC",
            "contact_phone": "+251911001122",
            "description": "Daily roasted Yirgacheffe.",
            "area": str(area.pk),
        },
        format="json",
        HTTP_IDEMPOTENCY_KEY="e2e-seller-app-1",
    )
    assert app_resp.status_code == 201
    assert app_resp.data["status"] == "pending"

    # 3. Admin approves application
    admin_client = APIClient()
    admin_client.force_authenticate(user=admin)
    approve_resp = admin_client.post(
        f"/api/v1/seller-applications/{app_resp.data['id']}/review/",
        {"decision": "approve", "review_notes": "Verified"},
        format="json",
    )
    assert approve_resp.status_code == 200
    assert approve_resp.data["status"] == "approved"

    # 4. Seller publishes a listing
    create_resp = mobile.post(
        "/api/v1/listings/",
        {
            "title": "Yirgacheffe 2kg Bag",
            "description": "Roasted today",
            "price": "1850.00",
            "quantity_available": "10",
            "quantity_unit": "bags",
            "location_details": "Bole Medhanialem Shop #12",
            "duration_minutes": 300,
            "category": str(category.pk),
        },
        format="json",
        HTTP_IDEMPOTENCY_KEY="e2e-listing-1",
    )
    assert create_resp.status_code == 201
    listing_id = create_resp.data["id"]

    # 5. Public guest discovers it in /discovery/summary/
    guest = APIClient()
    disc_resp = guest.get("/api/v1/discovery/summary/", {"q": "Yirgacheffe"})
    assert disc_resp.status_code == 200
    assert disc_resp.data["listings"]["count"] == 1
    assert disc_resp.data["listings"]["results"][0]["id"] == listing_id

    # 6. Seller edits price and marks sold -> hidden from public discovery
    patch_resp = mobile.patch(
        f"/api/v1/listings/{listing_id}/",
        {"price": "1750.00"},
        format="json",
    )
    assert patch_resp.status_code == 200
    assert patch_resp.data["price"] == "1750.00"

    sold_resp = mobile.post(f"/api/v1/listings/{listing_id}/mark-sold/")
    assert sold_resp.status_code == 200
    assert sold_resp.data["status"] == "sold"
    assert sold_resp.data["sold_at"] is not None

    disc_after_sold = guest.get("/api/v1/discovery/summary/")
    assert disc_after_sold.status_code == 200
    assert disc_after_sold.data["listings"]["count"] == 0


def test_production_settings_security_invariants():
    env = os.environ.copy()
    env["DJANGO_SETTINGS_MODULE"] = "config.settings.production"
    env["DJANGO_SECRET_KEY"] = "prod-check-secret-key-with-plenty-of-entropy-123456"
    env["DJANGO_ALLOWED_HOSTS"] = "api.lebleb.et"
    env["DJANGO_DEBUG"] = "False"

    script = (
        "import django; django.setup(); "
        "from django.conf import settings; "
        "assert settings.DEBUG is False; "
        "assert settings.SESSION_COOKIE_SECURE is True; "
        "assert settings.CSRF_COOKIE_SECURE is True; "
        "assert settings.SECURE_SSL_REDIRECT is True; "
        "assert settings.SECURE_PROXY_SSL_HEADER == ('HTTP_X_FORWARDED_PROTO', 'https'); "
        "assert settings.ALLOWED_HOSTS == ['api.lebleb.et']; "
        "print('PROD_OK')"
    )
    result = subprocess.run(
        [sys.executable, "-c", script],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert "PROD_OK" in result.stdout
