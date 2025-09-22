"""
Django views for the Game of Thrones Wall Construction Simulation API.

This module contains viewsets and views for handling wall profiles,
file uploads, cost calculations, and team activities.
"""

from rest_framework import viewsets, status, generics
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.request import Request
from rest_framework.permissions import AllowAny
from django.http import HttpResponseBadRequest, JsonResponse
from django.conf import settings
from django.views.decorators.csrf import csrf_exempt
from django.utils.decorators import method_decorator
from django.core.exceptions import ValidationError
from typing import Any, Dict, List, Union
import os
from .models import WallProfile, DailyProgress, TeamActivity
from .serializers import (
    WallProfileSerializer, ProfileCreateSerializer, DailyIceResponseSerializer,
    CostOverviewResponseSerializer, OverallCostResponseSerializer, TeamActivitySerializer
)
from .services import CalculationService, FileProcessingService, WallSimulationService
from .config import ALLOWED_FILE_EXTENSIONS, MAX_FILE_SIZE


class WallProfileViewSet(viewsets.ModelViewSet):
    """ViewSet for WallProfile CRUD operations"""
    queryset = WallProfile.objects.all()
    serializer_class = WallProfileSerializer
    permission_classes = [AllowAny]

    def get_serializer_class(self) -> type:
        """Return appropriate serializer class."""
        if self.action == 'create':
            return ProfileCreateSerializer
        return WallProfileSerializer

    @action(detail=False, methods=['post'])
    def load(self, request: Request) -> Response:
        """Load profiles from uploaded file."""
        try:
            if 'file' not in request.FILES:
                return Response(
                    {'error': 'No file provided'},
                    status=status.HTTP_400_BAD_REQUEST
                )

            uploaded_file = request.FILES['file']

            # Validate file size
            if uploaded_file.size > MAX_FILE_SIZE:
                return Response(
                    {'error': f'File size exceeds {MAX_FILE_SIZE // (1024*1024)}MB limit'},
                    status=status.HTTP_400_BAD_REQUEST
                )

            # Validate file extension
            file_ext = os.path.splitext(uploaded_file.name)[1].lower()
            if file_ext not in ALLOWED_FILE_EXTENSIONS:
                return Response(
                    {'error': f'File type {file_ext} not allowed. Allowed: {ALLOWED_FILE_EXTENSIONS}'},
                    status=status.HTTP_400_BAD_REQUEST
                )

            # Read file content
            try:
                content = uploaded_file.read().decode('utf-8')
            except UnicodeDecodeError:
                return Response(
                    {'error': 'File must be UTF-8 encoded'},
                    status=status.HTTP_400_BAD_REQUEST
                )

            # Parse file content - create one profile per line
            try:
                profiles_data = FileProcessingService.parse_config_file_multiple_profiles(
                    content,
                    filename=uploaded_file.name
                )
            except Exception as e:
                return Response(
                    {'error': str(e)},
                    status=status.HTTP_400_BAD_REQUEST
                )

            # Create profiles with cross-profile team management if num_teams is specified
            num_teams = request.data.get('num_teams')

            
            if num_teams is not None:
                # Check if we're in test mode to avoid threading issues
                if getattr(settings, 'TESTING', False):
                    # In test mode, create profiles without threading
                    created_profiles = []
                    for profile_data in profiles_data:
                        profile = WallSimulationService.create_profile(
                            name=profile_data['name'],
                            sections_data=profile_data['sections_data'],
                            num_teams=int(num_teams)
                        )
                        created_profiles.append(profile)
                else:
                    # Use cross-profile threading for better team utilization
                    created_profiles = WallSimulationService.create_profiles_cross_thread(
                        profiles_data=profiles_data,
                        num_teams=int(num_teams)
                    )
            else:
                # Create profiles independently (unlimited teams per profile)
                created_profiles = []
                for profile_data in profiles_data:
                    profile = WallSimulationService.create_profile(
                        name=profile_data['name'],
                        sections_data=profile_data['sections_data'],
                        num_teams=None
                    )
                    created_profiles.append(profile)

            serializer = WallProfileSerializer(created_profiles, many=True)
            return Response(serializer.data, status=status.HTTP_201_CREATED)

        except Exception as e:
            return Response(
                {'error': str(e)},
                status=status.HTTP_400_BAD_REQUEST
            )

    @action(detail=True, methods=['get'], url_path='days/(?P<day>[^/.]+)')
    def daily_ice(self, request: Request, pk: str = None, day: str = None) -> Response:
        """Get daily ice usage for a specific day."""
        try:
            profile = self.get_object()
            day = self._validate_day_param(day)
            data = CalculationService.get_daily_ice_usage(profile, day)
            serializer = DailyIceResponseSerializer(data)
            return Response(serializer.data)

        except (ValueError, ValidationError) as e:
            return Response(
                {'error': str(e)},
                status=status.HTTP_400_BAD_REQUEST
            )

    @action(detail=True, methods=['get'], url_name='profile-overview', url_path='overview')
    def profile_overview(self, request: Request, pk: str = None) -> Response:
        """Get cost overview for a specific profile (all days)."""
        try:
            profile = self.get_object()
            data = CalculationService.get_profile_cost_overview(profile)
            serializer = CostOverviewResponseSerializer(data)
            return Response(serializer.data)

        except Exception as e:
            return Response(
                {'error': str(e)},
                status=status.HTTP_400_BAD_REQUEST
            )

    @action(detail=False, methods=['get'])
    def overview(self, request: Request) -> Response:
        """Get overall cost overview across all profiles (all days)."""
        data = CalculationService.get_overall_cost_overview()
        serializer = OverallCostResponseSerializer(data)
        return Response(serializer.data)

    @action(detail=True, methods=['get'], url_path='overview/(?P<day>[^/.]+)')
    def profile_overview_with_day(self, request: Request, pk: str = None, day: str = None) -> Response:
        """Get cost overview for a specific profile up to specific day."""
        try:
            profile = self.get_object()
            day = self._validate_day_param(day)
            data = CalculationService.get_profile_cost_overview(profile, day)
            serializer = CostOverviewResponseSerializer(data)
            return Response(serializer.data)

        except (ValueError, ValidationError) as e:
            return Response(
                {'error': str(e)},
                status=status.HTTP_400_BAD_REQUEST
            )

    @action(detail=False, methods=['get'], url_path='overview/(?P<day>[^/.]+)')
    def overview_with_day(self, request: Request, day: str = None) -> Response:
        """Get overall cost overview across all profiles up to specific day."""
        try:
            day = self._validate_day_param(day)
            data = CalculationService.get_overall_cost_overview(day)
            serializer = OverallCostResponseSerializer(data)
            return Response(serializer.data)

        except (ValueError, ValidationError) as e:
            return Response(
                {'error': str(e)},
                status=status.HTTP_400_BAD_REQUEST
            )

    def _validate_day_param(self, day_str: str) -> int:
        """Validate and convert day parameter"""
        try:
            day = int(day_str)
            if day < 1:
                raise ValueError
            return day
        except ValueError:
            raise ValidationError("Day must be a positive integer")

    @action(detail=True, methods=['get'])
    def activities(self, request: Request, pk: str = None) -> Response:
        """Get team activities for a profile."""
        profile = self.get_object()
        activities = profile.team_activities.all()
        serializer = TeamActivitySerializer(activities, many=True)
        return Response(serializer.data)
