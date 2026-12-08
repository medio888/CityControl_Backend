from rest_framework import status
from rest_framework.exceptions import APIException
from rest_framework.views import exception_handler


class DomainError(APIException):
    status_code = status.HTTP_400_BAD_REQUEST
    default_detail = "Business rule violation."
    default_code = "domain_error"


def custom_exception_handler(exc, context):
    response = exception_handler(exc, context)

    if response is not None:
        detail = response.data

        if isinstance(detail, dict) and "detail" in detail:
            response.data = {
                "error": str(detail["detail"]),
                "details": detail,
            }
        elif isinstance(detail, dict) and "error" not in detail:
            response.data = {
                "error": "Validation error.",
                "details": detail,
            }
        elif isinstance(detail, list):
            response.data = {
                "error": " ".join(str(item) for item in detail),
                "details": detail,
            }

    return response
