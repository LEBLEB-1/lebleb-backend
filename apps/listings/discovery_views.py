from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.categories.models import Category
from apps.categories.serializers import CategorySerializer
from apps.common.pagination import StandardResultsSetPagination

from .queries import apply_listing_filters, public_listing_queryset
from .serializers import ListingReadSerializer


class DiscoveryListingPageSerializer(serializers.Serializer):
    count = serializers.IntegerField()
    next = serializers.URLField(allow_null=True)
    previous = serializers.URLField(allow_null=True)
    results = ListingReadSerializer(many=True)


class DiscoverySummarySerializer(serializers.Serializer):
    categories = CategorySerializer(many=True)
    listings = DiscoveryListingPageSerializer()


class DiscoverySummaryAPIView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(
        parameters=[
            OpenApiParameter(
                "category",
                OpenApiTypes.UUID,
                OpenApiParameter.QUERY,
                description="Filter by category UUID.",
            ),
            OpenApiParameter(
                "area",
                OpenApiTypes.UUID,
                OpenApiParameter.QUERY,
                description="Filter by area UUID.",
            ),
            OpenApiParameter(
                "q",
                OpenApiTypes.STR,
                OpenApiParameter.QUERY,
                description="Search listing titles and descriptions.",
            ),
            OpenApiParameter(
                "ordering",
                OpenApiTypes.STR,
                OpenApiParameter.QUERY,
                description=(
                    "created_at, expires_at, or price; prefix with '-' "
                    "for descending order."
                ),
            ),
            OpenApiParameter(
                "page",
                OpenApiTypes.INT,
                OpenApiParameter.QUERY,
            ),
            OpenApiParameter(
                "page_size",
                OpenApiTypes.INT,
                OpenApiParameter.QUERY,
                description="Page size is capped at 100.",
            ),
        ],
        responses=DiscoverySummarySerializer,
    )
    def get(self, request):
        queryset = apply_listing_filters(
            public_listing_queryset(),
            request.query_params,
        )
        paginator = StandardResultsSetPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        listing_results = ListingReadSerializer(
            page,
            many=True,
            context={"request": request},
        ).data
        categories = CategorySerializer(
            Category.objects.filter(is_active=True)
            .select_related("parent")
            .order_by("name"),
            many=True,
        ).data

        return Response(
            {
                "categories": categories,
                "listings": {
                    "count": paginator.page.paginator.count,
                    "next": paginator.get_next_link(),
                    "previous": paginator.get_previous_link(),
                    "results": listing_results,
                },
            }
        )
