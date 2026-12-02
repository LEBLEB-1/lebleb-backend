from types import SimpleNamespace

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser, Group

from apps.auth.accounts.permissions import (
    IsApprovedSeller,
    IsModerator,
    IsPlatformAdmin,
    IsRegisteredUser,
)
from apps.auth.accounts.roles import ROLE_GROUP_NAMES


@pytest.mark.django_db
def test_role_groups_are_created_by_migrations():
    actual_names = set(Group.objects.values_list("name", flat=True))

    assert set(ROLE_GROUP_NAMES).issubset(actual_names)


@pytest.mark.django_db
def test_superuser_requires_explicit_platform_role_membership():
    user = get_user_model().objects.create_superuser(
        username="unassigned-superuser",
        password="Secure-Password-483!",
    )
    permission = IsPlatformAdmin()
    request = SimpleNamespace(user=user)

    assert not permission.has_permission(request, view=None)

    user.groups.add(Group.objects.get(name="PlatformAdmins"))
    assert permission.has_permission(request, view=None)


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("permission_class", "role_name", "other_role"),
    [
        (IsPlatformAdmin, "PlatformAdmins", "Moderators"),
        (IsModerator, "Moderators", "RegisteredUsers"),
        (IsRegisteredUser, "RegisteredUsers", "ApprovedSellers"),
        (IsApprovedSeller, "ApprovedSellers", "PlatformAdmins"),
    ],
)
def test_role_permission_requires_its_own_group(
    permission_class,
    role_name,
    other_role,
):
    user = get_user_model().objects.create_user(username="role-member")
    role = Group.objects.get(name=role_name)
    other_group = Group.objects.get(name=other_role)
    permission = permission_class()
    request = SimpleNamespace(user=user)

    assert not permission.has_permission(
        SimpleNamespace(user=AnonymousUser()),
        view=None,
    )

    user.groups.add(role)
    assert permission.has_permission(request, view=None)

    user.groups.set([other_group])
    assert not permission.has_permission(request, view=None)
