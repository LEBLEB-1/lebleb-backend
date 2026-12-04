from rest_framework.permissions import BasePermission

from apps.auth.sellers.models import SellerProfile
from apps.common.authorization import user_has_any_role

from .roles import APPROVED_SELLERS, MODERATORS, PLATFORM_ADMINS, REGISTERED_USERS


class IsInRole(BasePermission):
    group_name: str = ""

    def has_permission(self, request, view):
        return user_has_any_role(request.user, (self.group_name,))


class IsPlatformAdmin(IsInRole):
    group_name = PLATFORM_ADMINS


class IsModerator(BasePermission):
    def has_permission(self, request, view):
        return user_has_any_role(
            request.user,
            (MODERATORS, PLATFORM_ADMINS),
        )


class IsRegisteredUser(IsInRole):
    group_name = REGISTERED_USERS
    message = "Use an account with the RegisteredUsers role for this action."


class IsApprovedSeller(IsInRole):
    group_name = APPROVED_SELLERS
    message = "Only approved sellers can create or change listings."

    def has_permission(self, request, view):
        if not user_has_any_role(request.user, (APPROVED_SELLERS,)):
            return False
        return SellerProfile.objects.filter(
            user=request.user,
            approval_status=SellerProfile.ApprovalStatus.APPROVED,
        ).exists()


class IsModeratorOrPlatformAdmin(BasePermission):
    def has_permission(self, request, view):
        return user_has_any_role(request.user, (MODERATORS, PLATFORM_ADMINS))


class IsPlatformAdminOrOwner(BasePermission):
    message = "Only PlatformAdmins or the Platform Owner may manage accounts."

    def has_permission(self, request, view):
        return user_has_any_role(request.user, (PLATFORM_ADMINS,))


class IsPlatformOwner(BasePermission):
    message = "Only the Platform Owner may grant or revoke privileged roles."

    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.is_active
            and request.user.is_superuser
        )
