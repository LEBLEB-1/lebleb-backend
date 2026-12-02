import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from rest_framework.test import APIClient


@pytest.mark.django_db
def test_registration_login_current_user_and_logout_session_flow():
    client = APIClient(enforce_csrf_checks=True)
    csrf_response = client.get("/api/v1/auth/csrf/")
    csrf_token = csrf_response.data["csrfToken"]

    register_response = client.post(
        "/api/v1/auth/register/",
        {
            "username": "api-seller",
            "password": "Secure-Password-483!",
            "phone_number": "+251911111111",
            "groups": ["PlatformAdmins"],
        },
        format="json",
        HTTP_X_CSRFTOKEN=csrf_token,
    )

    assert register_response.status_code == 201
    assert "password" not in register_response.data
    assert register_response.data["roles"] == ["RegisteredUsers"]

    user = get_user_model().objects.get(username="api-seller")
    assert user.groups.filter(name="RegisteredUsers").exists()
    assert not user.groups.filter(name="PlatformAdmins").exists()

    login_response = client.post(
        "/api/v1/auth/login/",
        {"username": "api-seller", "password": "Secure-Password-483!"},
        format="json",
        HTTP_X_CSRFTOKEN=csrf_token,
    )
    assert login_response.status_code == 200
    assert client.get("/api/v1/auth/me/").data["username"] == "api-seller"
    refreshed_csrf_token = client.get("/api/v1/auth/csrf/").data["csrfToken"]

    logout_response = client.post(
        "/api/v1/auth/logout/",
        {},
        format="json",
        HTTP_X_CSRFTOKEN=refreshed_csrf_token,
    )
    assert logout_response.status_code == 204
    assert client.get("/api/v1/auth/me/").status_code == 403


@pytest.mark.django_db
def test_login_rejects_invalid_password():
    get_user_model().objects.create_user(
        username="known-user",
        password="Secure-Password-483!",
    )
    client = APIClient()
    csrf_token = client.get("/api/v1/auth/csrf/").data["csrfToken"]

    response = client.post(
        "/api/v1/auth/login/",
        {"username": "known-user", "password": "not-the-password"},
        format="json",
        HTTP_X_CSRFTOKEN=csrf_token,
    )

    assert response.status_code == 401
    assert response.data["detail"] == "Invalid username or password."
