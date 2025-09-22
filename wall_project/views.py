"""
Custom views for handling error pages.
"""

from django.shortcuts import render
from django.http import HttpResponseNotFound, HttpResponseServerError
from rest_framework.response import Response
from rest_framework import status


def custom_404(request, exception=None):
    """
    Custom 404 error page handler.
    Returns JSON for API routes, HTML for others.
    """
    if request.path.startswith('/api/'):
        return Response(
            {'detail': 'The requested resource was not found.'},
            status=status.HTTP_404_NOT_FOUND
        )
    return render(request, '404.html', status=404)


def custom_500(request):
    """
    Custom 500 error page handler.
    """
    return render(request, '500.html', status=500)