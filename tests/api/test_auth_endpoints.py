import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient


PASSWORD = "Secure-Password-483!"


@pytest.mark.django_db
def test_registration_and_jwt_authentication_work_without_csrf():
    client = APIClient(enforce_csrf_checks=True)
    register_response = client.post(
        "/api/v1/auth/register/",
        {
            "username": "api-seller",
            "password": PASSWORD,
            "phone_number": "+251911111111",
            "groups": ["PlatformAdmins"],
        },
        format="json",
    )

    assert register_response.status_code == 201
    assert "password" not in register_response.data
    assert register_response.data["roles"] == ["RegisteredUsers"]

    user = get_user_model().objects.get(username="api-seller")
    assert user.groups.filter(name="RegisteredUsers").exists()
    assert not user.groups.filter(name="PlatformAdmins").exists()

    login_response = client.post(
        "/api/v1/auth/login/",
        {"username": "api-seller", "password": PASSWORD},
        format="json",
    )
    assert login_response.status_code == 200
    assert set(login_response.data) == {"access", "refresh", "user"}
    assert login_response.data["user"]["username"] == "api-seller"
    assert login_response.data["user"]["roles"] == ["RegisteredUsers"]

    client.credentials(
        HTTP_AUTHORIZATION=f"Bearer {login_response.data['access']}"
    )
    current_user_response = client.get("/api/v1/auth/me/")
    assert current_user_response.status_code == 200
    assert current_user_response.data["username"] == "api-seller"

    logout_response = client.post(
        "/api/v1/auth/logout/",
        {"refresh": login_response.data["refresh"]},
        format="json",
    )
    assert logout_response.status_code == 204

    refresh_response = APIClient().post(
        "/api/v1/auth/token/refresh/",
        {"refresh": login_response.data["refresh"]},
        format="json",
    )
    assert refresh_response.status_code == 401

    # Access tokens remain valid until expiry; logout revokes the refresh token.
    assert client.get("/api/v1/auth/me/").status_code == 200


@pytest.mark.django_db
def test_login_rejects_invalid_password_with_json_response():
    get_user_model().objects.create_user(
        username="known-user",
        password=PASSWORD,
    )

    response = APIClient().post(
        "/api/v1/auth/login/",
        {"username": "known-user", "password": "not-the-password"},
        format="json",
    )

    assert response.status_code == 401
    assert response["Content-Type"].startswith("application/json")
    assert "detail" in response.data


@pytest.mark.django_db
def test_refresh_rotates_refresh_token_and_verify_accepts_access_token():
    get_user_model().objects.create_user(
        username="refresh-user",
        password=PASSWORD,
    )
    client = APIClient()
    login_response = client.post(
        "/api/v1/auth/login/",
        {"username": "refresh-user", "password": PASSWORD},
        format="json",
    )
    assert login_response.status_code == 200

    refresh_response = client.post(
        "/api/v1/auth/token/refresh/",
        {"refresh": login_response.data["refresh"]},
        format="json",
    )
    assert refresh_response.status_code == 200
    assert set(refresh_response.data) == {"access", "refresh"}
    assert refresh_response.data["refresh"] != login_response.data["refresh"]

    replay_response = client.post(
        "/api/v1/auth/token/refresh/",
        {"refresh": login_response.data["refresh"]},
        format="json",
    )
    assert replay_response.status_code == 401

    verify_response = client.post(
        "/api/v1/auth/token/verify/",
        {"token": refresh_response.data["access"]},
        format="json",
    )
    assert verify_response.status_code == 200


@pytest.mark.django_db
def test_protected_endpoint_requires_a_bearer_token():
    response = APIClient().get("/api/v1/auth/me/")

    assert response.status_code == 401
    assert response["Content-Type"].startswith("application/json")


@pytest.mark.django_db
def test_registration_password_validation_and_duplicate_username_errors():
    client = APIClient()
    get_user_model().objects.create_user(
        username="duplicate-user",
        password=PASSWORD,
    )

    duplicate = client.post(
        "/api/v1/auth/register/",
        {"username": "duplicate-user", "password": "Other-Password-492!"},
        format="json",
    )
    weak_password = client.post(
        "/api/v1/auth/register/",
        {"username": "new-user", "password": "123"},
        format="json",
    )

    assert duplicate.status_code == 400
    assert "username" in duplicate.data
    assert weak_password.status_code == 400
    assert "password" in weak_password.data
