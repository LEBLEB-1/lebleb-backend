from rest_framework import status
from rest_framework.exceptions import APIException


class Conflict(APIException):
    status_code = 409
    default_detail = "The request conflicts with the current resource state."
    default_code = "conflict"


class APIErrorResponseMixin:
    not_found_error_code = "resource_not_found"

    def handle_exception(self, exc):
        response = super().handle_exception(exc)
        if response is None:
            return None

        payload = response.data
        detail = payload.get("detail") if isinstance(payload, dict) else None
        details = None if detail is not None else payload

        if response.status_code == status.HTTP_400_BAD_REQUEST:
            code = "validation_error"
            message = "Request validation failed. See details for field errors."
        elif response.status_code == status.HTTP_401_UNAUTHORIZED:
            code = "authentication_required"
            message = str(detail or "Valid authentication credentials are required.")
        elif response.status_code == status.HTTP_403_FORBIDDEN:
            code = "permission_denied"
            message = str(detail or "You are not authorized to perform this action.")
        elif response.status_code == status.HTTP_404_NOT_FOUND:
            code = getattr(detail, "code", None)
            if code == "not_found" or code is None:
                code = self.not_found_error_code
            message = str(detail or "The requested resource was not found.")
        elif response.status_code == status.HTTP_409_CONFLICT:
            code = getattr(detail, "code", "conflict")
            message = str(detail or "The request conflicts with the current state.")
        elif response.status_code == status.HTTP_429_TOO_MANY_REQUESTS:
            code = "rate_limited"
            message = str(detail or "Too many requests. Try again shortly.")
        else:
            code = getattr(detail, "code", "request_failed")
            message = str(detail or "The request could not be completed.")

        response.data = {
            "error": {
                "code": code,
                "message": message,
                "details": details,
            }
        }
        return response
