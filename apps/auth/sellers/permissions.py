from rest_framework.permissions import BasePermission


class CanReviewSellerApplication(BasePermission):
    message = (
        "Only PlatformAdmins with seller-review permissions may review "
        "applications. Applicants cannot review their own applications."
    )

    def has_permission(self, request, view):
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and (
                user.is_superuser
                or user.has_perm("sellers.review_seller_application")
            )
        )
