"""
Django REST framework serializers for the Game of Thrones Wall Construction Simulation API.

This module contains serializers for all models including wall profiles,
sections, daily progress, and team activities.
"""
from rest_framework import serializers
from .models import WallProfile, WallSection, DailyProgress, TeamActivity
from .validators import SectionDataValidator


class WallSectionSerializer(serializers.ModelSerializer):
    """Serializer for WallSection model."""

    remaining_height = serializers.SerializerMethodField()

    class Meta:
        model = WallSection
        fields = ['id', 'initial_height', 'current_height', 'target_height', 'section_index', 'remaining_height']

    def get_remaining_height(self, obj: WallSection) -> int:
        return obj.get_remaining_height()


class WallProfileSerializer(serializers.ModelSerializer):
    """Serializer for WallProfile model."""

    section_count = serializers.SerializerMethodField()
    sections = WallSectionSerializer(many=True, read_only=True)

    class Meta:
        model = WallProfile
        fields = ['id', 'name', 'sections_data', 'num_teams', 'created_at', 'updated_at', 'section_count', 'sections']

    def get_section_count(self, obj: WallProfile) -> int:
        return obj.get_section_count()

    def validate_sections_data(self, value: str) -> str:
        """Validate sections data."""
        SectionDataValidator.validate_sections_data(value)
        return value

    def validate_num_teams(self, value: int) -> int:
        """Validate number of teams."""
        if value is not None and value < 1:
            raise serializers.ValidationError("Number of teams must be positive or null")
        return value


class DailyIceResponseSerializer(serializers.Serializer):
    """Serializer for daily ice usage response"""
    day = serializers.CharField()
    ice_amount = serializers.CharField()


class CostOverviewResponseSerializer(serializers.Serializer):
    """Serializer for cost overview response"""
    day = serializers.CharField(allow_null=True)
    profile_id = serializers.CharField(allow_null=True)
    total_cost = serializers.CharField()
    total_ice_used = serializers.CharField()
    sections_completed = serializers.CharField()
    days_worked = serializers.CharField()


class OverallCostResponseSerializer(serializers.Serializer):
    """Serializer for overall cost response"""
    day = serializers.CharField(allow_null=True)
    total_cost = serializers.CharField()
    total_ice_used = serializers.CharField()
    sections_completed = serializers.CharField()
    profiles_worked = serializers.CharField()


class ProfileCreateSerializer(serializers.ModelSerializer):
    """Serializer for creating a new profile."""

    class Meta:
        model = WallProfile
        fields = ['id', 'name', 'sections_data', 'num_teams']
        read_only_fields = ['id']

    def validate_sections_data(self, value: str) -> str:
        """Validate sections data."""
        SectionDataValidator.validate_sections_data(value)
        return value

    def validate_num_teams(self, value: int) -> int:
        """Validate number of teams."""
        if value is not None and value < 1:
            raise serializers.ValidationError("Number of teams must be positive or null")
        return value

    def create(self, validated_data: dict) -> WallProfile:
        """Create profile with simulation."""
        from .services import WallSimulationService

        profile = WallSimulationService.create_profile(
            name=validated_data.get('name'),
            sections_data=validated_data['sections_data'],
            num_teams=validated_data.get('num_teams')
        )

        return profile


class TeamActivitySerializer(serializers.ModelSerializer):
    """Serializer for team activities"""
    timestamp = serializers.DateTimeField(format='%Y-%m-%d %H:%M:%S')

    class Meta:
        model = TeamActivity
        fields = ['id', 'team_id', 'day', 'action', 'section_id', 'timestamp']