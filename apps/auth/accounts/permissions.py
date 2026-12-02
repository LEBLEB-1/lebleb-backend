from rest_framework.permissions import BasePermission

from apps.common.authorization import user_has_any_role

from .roles import APPROVED_SELLERS, MODERATORS, PLATFORM_ADMINS, REGISTERED_USERS


class IsInRole(BasePermission):
    group_name: str = ""

    def has_permission(self, request, view):
        return user_has_any_role(request.user, (self.group_name,))


class IsPlatformAdmin(IsInRole):
    group_name = PLATFORM_ADMINS


class IsModerator(IsInRole):
    group_name = MODERATORS


class IsRegisteredUser(IsInRole):
    group_name = REGISTERED_USERS


class IsApprovedSeller(IsInRole):
    group_name = APPROVED_SELLERS


class IsModeratorOrPlatformAdmin(BasePermission):
    def has_permission(self, request, view):
        return user_has_any_role(request.user, (MODERATORS, PLATFORM_ADMINS))
