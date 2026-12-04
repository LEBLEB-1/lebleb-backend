from rest_framework import mixins, status
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.viewsets import GenericViewSet, ReadOnlyModelViewSet
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_view

from apps.auth.accounts.permissions import IsRegisteredUser
from apps.common.exceptions import APIErrorResponseMixin

from .models import SellerApplication, SellerProfile
from .permissions import CanReviewSellerApplication
from .serializers import (
    ReviewSellerApplicationSerializer,
    SellerApplicationSerializer,
    SellerProfileSerializer,
)
from .services import review_seller_application


class SellerProfileViewSet(APIErrorResponseMixin, ReadOnlyModelViewSet):
    permission_classes = [AllowAny]
    serializer_class = SellerProfileSerializer
    queryset = SellerProfile.objects.filter(
        approval_status=SellerProfile.ApprovalStatus.APPROVED,
        user__is_active=True,
    ).select_related("user", "area")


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
    APIErrorResponseMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    GenericViewSet,
):
    not_found_error_code = "seller_application_not_found"
    queryset = SellerApplication.objects.select_related(
        "user",
        "reviewed_by",
        "area",
    )
    serializer_class = SellerApplicationSerializer

    def get_permissions(self):
        if self.action == "create":
            permission_classes = [IsRegisteredUser]
        elif self.action == "review":
            permission_classes = [CanReviewSellerApplication]
        else:
            permission_classes = [IsAuthenticated]
        return [permission() for permission in permission_classes]

    def get_queryset(self):
        queryset = super().get_queryset()
        user = self.request.user
        if user.is_superuser or user.has_perm("sellers.view_seller_applications"):
            return queryset
        return queryset.filter(user=user)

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
