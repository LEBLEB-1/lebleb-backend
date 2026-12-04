from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.auth.accounts.management_views import (
    ManagedUserDetailView,
    ManagedUserListView,
    ManagedUserRoleView,
    ManagedUserStatusView,
)
from apps.auth.accounts.urls import urlpatterns as auth_urlpatterns
from apps.auth.sellers.management_views import ManagedSellerViewSet
from apps.auth.sellers.views import SellerApplicationViewSet, SellerProfileViewSet
from apps.categories.views import CategoryViewSet
from apps.listings.discovery_views import DiscoverySummaryAPIView
from apps.listings.views import ListingViewSet
from apps.locations.views import AreaViewSet
from apps.moderation.views import AuditEventViewSet, ReportViewSet


router = DefaultRouter()
router.register("categories", CategoryViewSet, basename="category")
router.register("areas", AreaViewSet, basename="area")
router.register("sellers", SellerProfileViewSet, basename="seller")
router.register(
    "management/sellers",
    ManagedSellerViewSet,
    basename="managed-seller",
)
router.register(
    "seller-applications",
    SellerApplicationViewSet,
    basename="seller-application",
)
router.register("listings", ListingViewSet, basename="listing")
router.register("reports", ReportViewSet, basename="report")
router.register(
    "moderation/audit-events",
    AuditEventViewSet,
    basename="audit-event",
)

urlpatterns = [
    path("", include("apps.common.urls")),
    path("auth/", include((auth_urlpatterns, "accounts"))),
    path("management/users/", ManagedUserListView.as_view(), name="managed-user-list"),
    path(
        "management/users/<uuid:user_id>/",
        ManagedUserDetailView.as_view(),
        name="managed-user-detail",
    ),
    path(
        "management/users/<uuid:user_id>/status/",
        ManagedUserStatusView.as_view(),
        name="managed-user-status",
    ),
    path(
        "management/users/<uuid:user_id>/roles/",
        ManagedUserRoleView.as_view(),
        name="managed-user-roles",
    ),
    path(
        "discovery/summary/",
        DiscoverySummaryAPIView.as_view(),
        name="discovery-summary",
    ),
    path("", include(router.urls)),
]
