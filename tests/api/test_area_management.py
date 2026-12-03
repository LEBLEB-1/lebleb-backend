import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from rest_framework.test import APIClient

from apps.locations.models import Area


def authenticated_client(username, group_name):
    user = get_user_model().objects.create_user(username=username)
    user.groups.add(Group.objects.get(name=group_name))
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.mark.django_db
def test_platform_admin_can_add_and_browse_hierarchical_areas():
    client = authenticated_client("area-platform-admin", "PlatformAdmins")
    root = client.post(
        "/api/v1/areas/",
        {"name": "Addis Ababa", "area_type": "city", "parent": None},
        format="json",
    )
    assert root.status_code == 201

    district = client.post(
        "/api/v1/areas/",
        {
            "name": "Bole",
            "area_type": "district",
            "parent": root.data["id"],
        },
        format="json",
    )
    assert district.status_code == 201
    assert str(district.data["parent"]) == str(root.data["id"])

    children = APIClient().get(
        "/api/v1/areas/",
        {"parent": root.data["id"], "area_type": "district"},
    )
    assert children.status_code == 200
    assert [item["name"] for item in children.data["results"]] == ["Bole"]

    roots = APIClient().get("/api/v1/areas/", {"parent": "null"})
    assert [item["name"] for item in roots.data["results"]] == ["Addis Ababa"]


@pytest.mark.django_db
def test_area_add_errors_are_clear_and_only_admins_can_create():
    registered_user = authenticated_client(
        "area-registered-user",
        "RegisteredUsers",
    )
    denied = registered_user.post(
        "/api/v1/areas/",
        {"name": "Bole", "area_type": "district"},
        format="json",
    )
    assert denied.status_code == 403
    assert denied.data["error"]["code"] == "permission_denied"
    assert "PlatformAdmins" in denied.data["error"]["message"]

    admin = authenticated_client("area-error-admin", "PlatformAdmins")
    created = admin.post(
        "/api/v1/areas/",
        {"name": "Bole", "area_type": "district"},
        format="json",
    )
    duplicate = admin.post(
        "/api/v1/areas/",
        {"name": "bole", "area_type": "district"},
        format="json",
    )
    invalid_parent = APIClient().get(
        "/api/v1/areas/",
        {"parent": "not-a-uuid"},
    )

    assert created.status_code == 201
    assert duplicate.status_code == 400
    assert duplicate.data["error"]["code"] == "validation_error"
    assert invalid_parent.status_code == 400
    assert invalid_parent.data["error"]["details"]["parent"] == (
        "Use an existing parent UUID or 'null'."
    )

    # Area definitions are curated records; APIs intentionally do not edit/delete them.
    assert (
        admin.patch(
            f"/api/v1/areas/{created.data['id']}/",
            {"name": "Changed"},
            format="json",
        ).status_code
        == 405
    )
