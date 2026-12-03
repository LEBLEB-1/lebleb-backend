from rest_framework import mixins, serializers
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny, BasePermission
from rest_framework.viewsets import GenericViewSet

from apps.auth.accounts.roles import PLATFORM_ADMINS
from apps.common.authorization import user_has_any_role
from apps.common.exceptions import APIErrorResponseMixin
from .models import Area
from .serializers import AreaSerializer


class CanAddArea(BasePermission):
    message = "Only PlatformAdmins or the Platform Owner may add areas."

    def has_permission(self, request, view):
        user = request.user
        return bool(
            user.is_authenticated
            and (
                user.is_superuser
                or user_has_any_role(user, (PLATFORM_ADMINS,))
            )
        )


class AreaViewSet(
    APIErrorResponseMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    GenericViewSet,
):
    serializer_class = AreaSerializer
    queryset = Area.objects.select_related("parent")

    def get_permissions(self):
        if self.action == "create":
            permission_classes = [CanAddArea]
        else:
            permission_classes = [AllowAny]
        return [permission() for permission in permission_classes]

    def get_queryset(self):
        queryset = super().get_queryset()
        if self.action != "list":
            return queryset

        parent = self.request.query_params.get("parent")
        if parent is not None:
            if parent.lower() == "null":
                queryset = queryset.filter(parent__isnull=True)
            else:
                try:
                    parent_id = serializers.UUIDField().run_validation(parent)
                except ValidationError as exc:
                    raise ValidationError(
                        {"parent": "Use an existing parent UUID or 'null'."}
                    ) from exc
                queryset = queryset.filter(parent_id=parent_id)

        area_type = self.request.query_params.get("area_type")
        if area_type:
            queryset = queryset.filter(area_type__iexact=area_type.strip())

        search = self.request.query_params.get("q")
        if search:
            queryset = queryset.filter(name__icontains=search.strip())
        return queryset
