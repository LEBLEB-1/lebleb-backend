from rest_framework import mixins, status
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.viewsets import GenericViewSet

from apps.auth.accounts.permissions import IsPlatformAdminOrOwner
from apps.common.exceptions import APIErrorResponseMixin

from .management_serializers import (
    ManagedSellerSerializer,
    SellerStatusChangeSerializer,
)
from .models import SellerProfile
from .services import change_seller_profile_status


class ManagedSellerViewSet(
    APIErrorResponseMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    GenericViewSet,
):
    permission_classes = [IsPlatformAdminOrOwner]
    serializer_class = ManagedSellerSerializer
    queryset = SellerProfile.objects.select_related("user", "area")
    http_method_names = ["get", "post", "head", "options"]

    @action(detail=True, methods=["post"])
    def suspend(self, request, pk=None):
        return self._change_status(request, pk, SellerProfile.ApprovalStatus.SUSPENDED)

    @action(detail=True, methods=["post"])
    def reinstate(self, request, pk=None):
        return self._change_status(request, pk, SellerProfile.ApprovalStatus.APPROVED)

    def _change_status(self, request, profile_id, target_status):
        serializer = SellerStatusChangeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        profile = change_seller_profile_status(
            profile_id=profile_id,
            actor=request.user,
            target_status=target_status,
            reason=serializer.validated_data["reason"],
        )
        return Response(
            self.get_serializer(profile).data,
            status=status.HTTP_200_OK,
        )
