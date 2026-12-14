import logging

from rest_framework.views import exception_handler

logger = logging.getLogger(__name__)


def custom_exception_handler(exc, context):
    response = exception_handler(exc, context)

    if response is None or response.status_code >= 500:
        request = context.get('request')
        logger.error(
            'Unhandled API exception (%s %s)',
            getattr(request, 'method', 'unknown'),
            getattr(request, 'path', 'unknown'),
            exc_info=(type(exc), exc, exc.__traceback__),
        )
    
    if response is not None and response.status_code == 400:
        first_field = next(iter(response.data))
        error_detail = response.data[first_field]
        
        if isinstance(error_detail, list):
            error_detail = error_detail[0]
            
        response.data = {
            "status": "error",
            "field": first_field,
            "message": str(error_detail)
        }
        
    return response
