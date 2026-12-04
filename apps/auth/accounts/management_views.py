from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.db import transaction
from django.db.models import Q
from drf_spectacular.utils import extend_schema
from rest_framework import generics
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.auth.accounts.permissions import (
    IsPlatformAdminOrOwner,
    IsPlatformOwner,
)
from apps.auth.accounts.roles import MODERATORS, PLATFORM_ADMINS
from apps.common.exceptions import APIErrorResponseMixin
from apps.moderation.models import AuditEvent

from .management_serializers import (
    ManagedUserSerializer,
    PrivilegedRoleChangeSerializer,
    UserStatusChangeSerializer,
)


User = get_user_model()


class ManagedUserListView(APIErrorResponseMixin, generics.ListAPIView):
    permission_classes = [IsPlatformAdminOrOwner]
    serializer_class = ManagedUserSerializer
    queryset = User.objects.prefetch_related("groups").order_by("username")

    def get_queryset(self):
        queryset = super().get_queryset()
        search = self.request.query_params.get("q", "").strip()
        if search:
            queryset = queryset.filter(
                Q(username__icontains=search)
                | Q(first_name__icontains=search)
                | Q(last_name__icontains=search)
                | Q(email__icontains=search)
            )

        is_active = self.request.query_params.get("is_active")
        if is_active is not None:
            if is_active.lower() not in ("true", "false"):
                raise ValidationError(
                    {"is_active": "Use 'true' or 'false'."}
                )
            queryset = queryset.filter(is_active=is_active.lower() == "true")
        return queryset


class ManagedUserDetailView(APIErrorResponseMixin, generics.RetrieveAPIView):
    permission_classes = [IsPlatformAdminOrOwner]
    serializer_class = ManagedUserSerializer
    queryset = User.objects.prefetch_related("groups")
    lookup_url_kwarg = "user_id"


class ManagedUserStatusView(APIErrorResponseMixin, APIView):
    permission_classes = [IsPlatformAdminOrOwner]

    @extend_schema(
        request=UserStatusChangeSerializer,
        responses=ManagedUserSerializer,
    )
    @transaction.atomic
    def patch(self, request, user_id):
        serializer = UserStatusChangeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = self._get_user(user_id)

        if not request.user.is_superuser and (
            user.is_superuser
            or user.groups.filter(
                name__in=(PLATFORM_ADMINS, MODERATORS)
            ).exists()
        ):
            raise PermissionDenied(
                "PlatformAdmins may only manage RegisteredUsers and sellers."
            )

        was_active = user.is_active
        user.is_active = serializer.validated_data["is_active"]
        if was_active != user.is_active:
            user.save(update_fields=("is_active",))
            AuditEvent.objects.create(
                actor=request.user,
                action="user.activated" if user.is_active else "user.deactivated",
                target_type="user",
                target_id=user.pk,
                reason=serializer.validated_data["reason"],
            )

        return Response(ManagedUserSerializer(user).data)

    @staticmethod
    def _get_user(user_id):
        try:
            return User.objects.select_for_update().prefetch_related("groups").get(
                pk=user_id
            )
        except User.DoesNotExist as exc:
            raise NotFound("User not found.", code="user_not_found") from exc


class ManagedUserRoleView(APIErrorResponseMixin, APIView):
    permission_classes = [IsPlatformOwner]

    @extend_schema(
        request=PrivilegedRoleChangeSerializer,
        responses=ManagedUserSerializer,
    )
    @transaction.atomic
    def post(self, request, user_id):
        serializer = PrivilegedRoleChangeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = ManagedUserStatusView._get_user(user_id)
        role = serializer.validated_data["role"]
        action = serializer.validated_data["action"]
        group = Group.objects.get(name=role)
        has_role = user.groups.filter(pk=group.pk).exists()

        if action == "grant" and not has_role:
            user.groups.add(group)
        elif action == "revoke" and has_role:
            user.groups.remove(group)
        else:
            return Response(ManagedUserSerializer(user).data)

        event_action = (
            "user.role.granted" if action == "grant" else "user.role.revoked"
        )
        AuditEvent.objects.create(
            actor=request.user,
            action=event_action,
            target_type="user",
            target_id=user.pk,
            reason=serializer.validated_data["reason"],
        )
        return Response(ManagedUserSerializer(user).data)
