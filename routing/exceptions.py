from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import exception_handler


class RoutePlanningError(Exception):
    """Base class for expected, user-facing errors during route planning."""

    status_code = status.HTTP_400_BAD_REQUEST

    def __init__(self, message, status_code=None):
        super().__init__(message)
        self.message = message
        if status_code is not None:
            self.status_code = status_code


class GeocodingError(RoutePlanningError):
    """Raised when an address can't be resolved to coordinates."""


class DirectionsError(RoutePlanningError):
    """Raised when the routing/directions provider fails or returns no route."""

    status_code = status.HTTP_502_BAD_GATEWAY


def api_exception_handler(exc, context):
    """
    Make RoutePlanningError (and subclasses) render as clean JSON errors
    instead of bubbling up as 500s.
    """
    if isinstance(exc, RoutePlanningError):
        return Response({"error": exc.message}, status=exc.status_code)
    return exception_handler(exc, context)
