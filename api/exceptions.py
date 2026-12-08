from rest_framework.views import exception_handler

def custom_exception_handler(exc, context):
    response = exception_handler(exc, context)
    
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
