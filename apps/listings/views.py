from django.db.models import Q
from django.utils import timezone
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import mixins, serializers, status
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.viewsets import GenericViewSet

from apps.auth.accounts.permissions import IsApprovedSeller
from apps.auth.accounts.roles import MODERATORS, PLATFORM_ADMINS
from apps.common.authorization import user_has_any_role
from apps.common.idempotency import get_idempotency_key

from .models import Listing
from .serializers import (
    ListingCreateSerializer,
    ListingReadSerializer,
    ListingUpdateSerializer,
)
from .services import create_listing, mark_listing_sold, update_listing, withdraw_listing


class ListingViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    GenericViewSet,
):
    queryset = Listing.objects.all()
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_permissions(self):
        if self.action in ("list", "retrieve"):
            permission_classes = [AllowAny]
        else:
            permission_classes = [IsApprovedSeller]
        return [permission() for permission in permission_classes]

    def get_queryset(self):
        queryset = Listing.objects.select_related(
            "seller",
            "seller__user",
            "category",
            "area",
        )
        user = self.request.user
        if user_has_any_role(user, (MODERATORS, PLATFORM_ADMINS)):
            pass
        else:
            public_listings = Q(
                status=Listing.Status.ACTIVE,
                expires_at__gt=timezone.now(),
            )
            owner_only_action = self.action in (
                "update",
                "partial_update",
                "mark_sold",
                "withdraw",
            )
            if owner_only_action and user.is_authenticated:
                queryset = queryset.filter(seller__user=user)
            elif user.is_authenticated:
                queryset = queryset.filter(
                    public_listings | Q(seller__user=user)
                ).distinct()
            else:
                queryset = queryset.filter(public_listings)

        if self.action == "list":
            category = self.request.query_params.get("category")
            area = self.request.query_params.get("area")
            search = self.request.query_params.get("q")
            if category:
                category_id = serializers.UUIDField().run_validation(category)
                queryset = queryset.filter(category_id=category_id)
            if area:
                area_id = serializers.UUIDField().run_validation(area)
                queryset = queryset.filter(area_id=area_id)
            if search:
                queryset = queryset.filter(
                    Q(title__icontains=search)
                    | Q(description__icontains=search)
                )
            ordering = self.request.query_params.get("ordering")
            if ordering:
                allowed_ordering = {"created_at", "expires_at", "price"}
                field = ordering.removeprefix("-")
                if field not in allowed_ordering:
                    raise ValidationError(
                        {"ordering": "Use created_at, expires_at, or price."}
                    )
                queryset = queryset.order_by(ordering)
        return queryset

    def get_serializer_class(self):
        if self.action == "create":
            return ListingCreateSerializer
        if self.action in ("update", "partial_update"):
            return ListingUpdateSerializer
        return ListingReadSerializer

    @extend_schema(
        parameters=[
            OpenApiParameter(
                name="Idempotency-Key",
                type=OpenApiTypes.STR,
                location=OpenApiParameter.HEADER,
                required=True,
            )
        ]
    )
    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        listing = create_listing(
            seller_user=request.user,
            listing_data=serializer.validated_data,
            idempotency_key=get_idempotency_key(request),
        )
        return Response(
            ListingReadSerializer(
                listing,
                context=self.get_serializer_context(),
            ).data,
            status=status.HTTP_201_CREATED,
        )

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop("partial", False)
        instance = self.get_object()
        serializer = self.get_serializer(
            instance,
            data=request.data,
            partial=partial,
        )
        serializer.is_valid(raise_exception=True)
        listing = update_listing(
            listing_id=instance.pk,
            actor=request.user,
            changes=serializer.validated_data,
        )
        return Response(
            ListingReadSerializer(
                listing,
                context=self.get_serializer_context(),
            ).data
        )

    @action(detail=True, methods=["post"], url_path="mark-sold")
    def mark_sold(self, request, pk=None):
        listing = mark_listing_sold(pk, request.user)
        return Response(
            ListingReadSerializer(
                listing,
                context=self.get_serializer_context(),
            ).data
        )

    @action(detail=True, methods=["post"])
    def withdraw(self, request, pk=None):
        listing = withdraw_listing(pk, request.user)
        return Response(
            ListingReadSerializer(
                listing,
                context=self.get_serializer_context(),
            ).data
        )
