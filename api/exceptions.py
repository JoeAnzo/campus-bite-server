import logging

from rest_framework.views import exception_handler

logger = logging.getLogger(__name__)


def custom_exception_handler(exc, context):
    response = exception_handler(exc, context)

    if response is None or response.status_code >= 500:
        request = context.get("request")
        logger.error(
            "Unhandled API exception (%s %s)",
            getattr(request, "method", "unknown"),
            getattr(request, "path", "unknown"),
            exc_info=(type(exc), exc, exc.__traceback__),
        )

    return response