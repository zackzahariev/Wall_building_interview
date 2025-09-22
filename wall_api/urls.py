"""
URL configuration for wall_api app
"""
from django.urls import path, include
from rest_framework.routers import DefaultRouter
from . import views

router = DefaultRouter()
router.register(r'profiles', views.WallProfileViewSet, basename='profile')

urlpatterns = [
    path('api/v1/', include(router.urls)),
    path('api/v1/profiles/<int:pk>/overview/<int:day>/', views.WallProfileViewSet.as_view({'get': 'profile_overview_with_day'})),
    path('api/v1/profiles/overview/<int:day>/', views.WallProfileViewSet.as_view({'get': 'overview_with_day'})),
]