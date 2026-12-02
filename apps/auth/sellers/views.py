from rest_framework import mixins, status
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.viewsets import GenericViewSet, ReadOnlyModelViewSet
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_view

from apps.auth.accounts.permissions import (
    IsModeratorOrPlatformAdmin,
    IsRegisteredUser,
)
from apps.auth.accounts.roles import MODERATORS, PLATFORM_ADMINS
from apps.common.authorization import user_has_any_role

from .models import SellerApplication, SellerProfile
from .serializers import (
    ReviewSellerApplicationSerializer,
    SellerApplicationSerializer,
    SellerProfileSerializer,
)
from .services import review_seller_application


class SellerProfileViewSet(ReadOnlyModelViewSet):
    permission_classes = [AllowAny]
    serializer_class = SellerProfileSerializer
    queryset = SellerProfile.objects.select_related("user")


@extend_schema_view(
    create=extend_schema(
        parameters=[
            OpenApiParameter(
                name="Idempotency-Key",
                type=OpenApiTypes.STR,
                location=OpenApiParameter.HEADER,
                required=True,
            )
        ]
    )
)
class SellerApplicationViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    GenericViewSet,
):
    queryset = SellerApplication.objects.select_related(
        "applicant",
        "reviewed_by",
    )
    serializer_class = SellerApplicationSerializer

    def get_permissions(self):
        if self.action == "create":
            permission_classes = [IsRegisteredUser]
        elif self.action == "review":
            permission_classes = [IsModeratorOrPlatformAdmin]
        else:
            permission_classes = [IsAuthenticated]
        return [permission() for permission in permission_classes]

    def get_queryset(self):
        queryset = super().get_queryset()
        if user_has_any_role(
            self.request.user,
            (MODERATORS, PLATFORM_ADMINS),
        ):
            return queryset
        return queryset.filter(applicant=self.request.user)

    def get_serializer_class(self):
        if self.action == "review":
            return ReviewSellerApplicationSerializer
        return SellerApplicationSerializer

    @action(detail=True, methods=["post"])
    def review(self, request, pk=None):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        application = review_seller_application(
            application_id=pk,
            reviewer=request.user,
            **serializer.validated_data,
        )
        return Response(
            SellerApplicationSerializer(
                application,
                context=self.get_serializer_context(),
            ).data,
            status=status.HTTP_200_OK,
        )
