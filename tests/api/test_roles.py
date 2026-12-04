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
from apps.auth.sellers.models import SellerProfile


@pytest.mark.django_db
def test_role_groups_are_created_by_migrations():
    actual_names = set(Group.objects.values_list("name", flat=True))

    assert set(ROLE_GROUP_NAMES).issubset(actual_names)


@pytest.mark.django_db
def test_platform_owner_superuser_has_all_role_permissions():
    user = get_user_model().objects.create_superuser(
        username="platform-owner",
        password="Secure-Password-483!",
    )
    SellerProfile.objects.create(
        user=user,
        display_name="Platform Owner Seller",
        seller_type="individual",
        public_phone="+251911111111",
        approval_status=SellerProfile.ApprovalStatus.APPROVED,
    )
    request = SimpleNamespace(user=user)

    for permission_class in (
        IsPlatformAdmin,
        IsModerator,
        IsRegisteredUser,
        IsApprovedSeller,
    ):
        assert permission_class().has_permission(request, view=None)


@pytest.mark.django_db
def test_platform_admin_inherits_moderator_permission():
    user = get_user_model().objects.create_user(username="moderator-admin")
    user.groups.add(Group.objects.get(name="PlatformAdmins"))

    assert IsModerator().has_permission(SimpleNamespace(user=user), view=None)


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
    if role_name == "ApprovedSellers":
        SellerProfile.objects.create(
            user=user,
            display_name="Role Test Seller",
            seller_type="individual",
            public_phone="+251911111111",
            approval_status=SellerProfile.ApprovalStatus.APPROVED,
        )
    assert permission.has_permission(request, view=None)

    user.groups.set([other_group])
    assert not permission.has_permission(request, view=None)
