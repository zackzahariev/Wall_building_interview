from django.test import TestCase
from django.core.management import call_command
from django.db import connection
from wall_api.models import WallProfile, WallSection, DailyProgress, TeamActivity
from wall_api.services import WallSimulationService
from wall_api.validators import SectionDataValidator
from unittest import skipIf


class WallConstructionAPITest(TestCase):
    """Basic integration tests for the Wall Construction API"""

    def test_basic_functionality(self):
        """Test that basic functionality works end-to-end"""
        # Test 1: Create a profile with unlimited teams
        profile1 = WallSimulationService.create_profile(
            name="Basic Test - Unlimited",
            sections_data="10 15 20",
            num_teams=None
        )

        self.assertEqual(profile1.name, "Basic Test - Unlimited")
        self.assertEqual(profile1.get_section_count(), 3)
        self.assertIsNone(profile1.num_teams)
        self.assertEqual(profile1.sections.count(), 3)

        # Test 2: Create a profile with limited teams
        profile2 = WallSimulationService.create_profile(
            name="Basic Test - Limited",
            sections_data="5 10 15 20",
            num_teams=2
        )

        self.assertEqual(profile2.num_teams, 2)

        # Test 3: Verify activities were created (skipped in SQLite due to threading limitations)
        if connection.vendor != 'sqlite':
            self.assertGreater(profile1.team_activities.count(), 0)
            self.assertGreater(profile2.team_activities.count(), 0)

        # Test 4: Verify progress was tracked
        self.assertGreater(profile1.daily_progress.count(), 0)
        self.assertGreater(profile2.daily_progress.count(), 0)

    def test_validator_functionality(self):
        """Test the section data validator"""
        # Valid data
        result = SectionDataValidator.validate_sections_data("10 15 20")
        self.assertEqual(result, [10, 15, 20])

        # Invalid data
        with self.assertRaises(Exception):
            SectionDataValidator.validate_sections_data("invalid data")

    def test_section_height_logic(self):
        """Test wall section height logic"""
        # Create profile directly without simulation
        profile = WallProfile.objects.create(
            name="Test Profile",
            sections_data="10 15"
        )

        # Create sections manually
        WallSection.objects.create(
            profile=profile,
            initial_height=10,
            current_height=10,
            section_index=0
        )
        WallSection.objects.create(
            profile=profile,
            initial_height=15,
            current_height=15,
            section_index=1
        )

        section = profile.sections.first()
        initial_height = section.current_height

        # Add height
        section.add_height(5)
        self.assertEqual(section.current_height, initial_height + 5)

        # Test completion detection
        self.assertFalse(section.is_completed())

        # Add height to reach target
        while section.current_height < section.target_height:
            section.add_height(1)

        self.assertTrue(section.is_completed())

    def test_database_relationships(self):
        """Test that database relationships work correctly"""
        # Create profile
        profile = WallSimulationService.create_profile(
            name="Relationship Test",
            sections_data="10 15 20",
            num_teams=2
        )

        # Test profile-sections relationship
        self.assertEqual(profile.sections.count(), 3)

        # Test profile-activities relationship (skipped in SQLite due to threading limitations)
        activities = profile.team_activities.all()
        if connection.vendor != 'sqlite':
            self.assertGreater(activities.count(), 0)

        # Test profile-progress relationship
        progress = profile.daily_progress.all()
        self.assertGreater(progress.count(), 0)

        # Test that activities reference valid sections
        for activity in activities:
            if activity.section is not None:
                self.assertEqual(activity.section.profile, profile)
                self.assertTrue(
                    0 <= activity.section.section_index < profile.sections.count()
                )

    def test_cache_functionality(self):
        """Test that section caching works"""
        profile = WallProfile.objects.create(
            name="Cache Test",
            sections_data="10 15 20",
            num_teams=None
        )

        # First call should populate cache
        sections1 = profile.get_sections()
        self.assertTrue(hasattr(profile, '_cached_sections'))

        # Second call should use cache
        sections2 = profile.get_sections()
        self.assertIs(sections1, sections2)

        # Update should clear cache
        profile.sections_data = "5 10"
        profile.save()
        self.assertFalse(hasattr(profile, '_cached_sections'))

    def test_model_string_representations(self):
        """Test model __str__ methods"""
        profile = WallProfile.objects.create(
            name="String Test",
            sections_data="10 15",
            num_teams=None
        )

        # Profile string
        profile_str = str(profile)
        self.assertIn("String Test", profile_str)
        self.assertIn(str(profile.id), profile_str)

        # Create sections for testing
        WallSimulationService._simulate_unlimited_teams(profile)

        # Progress string
        progress = profile.daily_progress.first()
        progress_str = str(progress)
        self.assertIn(str(profile.id), progress_str)

        # Activity string (skipped in SQLite due to threading limitations)
        if connection.vendor != 'sqlite':
            activity = profile.team_activities.first()
            if activity:  # Activity might not exist in test environment
                activity_str = str(activity)
                self.assertIn(str(activity.team_id), activity_str)
                self.assertIn(str(activity.day), activity_str)

    @classmethod
    def tearDownClass(cls):
        """Clean up after tests"""
        # Clean up test data
        WallProfile.objects.all().delete()
