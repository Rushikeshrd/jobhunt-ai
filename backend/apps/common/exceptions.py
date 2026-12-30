import logging

from django.db import OperationalError
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import exception_handler

logger = logging.getLogger(__name__)


def api_exception_handler(exc, context):
    """Give every API error the shape {"error": {"message", "details"}}."""
    if isinstance(exc, OperationalError):
        logger.error("Database unavailable: %s", exc)
        return Response(
            {"error": {"message": "The database is unavailable.", "details": None}},
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    response = exception_handler(exc, context)
    if response is None:
        return None  # Unexpected error: Django logs it and returns a 500.

    if isinstance(response.data, dict) and "detail" in response.data:
        response.data = {"error": {"message": str(response.data["detail"]), "details": None}}
    else:
        response.data = {"error": {"message": "Please correct the highlighted fields.", "details": response.data}}
    return response
