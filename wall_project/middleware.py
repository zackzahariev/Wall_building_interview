from django.http import JsonResponse
from rest_framework import status


class Api404Middleware:
    """
    Middleware to return JSON 404 responses for API routes.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)

        # If response is 404 and path starts with /api/, return JSON response
        if response.status_code == 404 and request.path.startswith('/api/'):
            return JsonResponse(
                {'detail': 'The requested resource was not found.'},
                status=status.HTTP_404_NOT_FOUND
            )

        return response