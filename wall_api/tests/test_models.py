from django.test import TestCase
from django.core.exceptions import ValidationError
from wall_api.models import WallProfile, WallSection, DailyProgress, TeamActivity
from wall_api.services import WallSimulationService
from wall_api.test_utils import QueryCountMixin


class WallProfileModelTest(TestCase, QueryCountMixin):
    def setUp(self):
        self.profile_data = {
            'name': 'Test Profile',
            'sections_data': '10 15 20',
            'num_teams': None
        }

    def test_create_profile(self):
        """Test profile creation"""
        profile = WallProfile.objects.create(**self.profile_data)
        self.assertEqual(profile.name, 'Test Profile')
        self.assertEqual(profile.get_section_count(), 3)
        self.assertIsNone(profile.num_teams)

    def test_get_sections_caching(self):
        """Test section data caching"""
        profile = WallProfile.objects.create(**self.profile_data)

        # First call should cache
        sections1 = profile.get_sections()
        self.assertEqual(sections1, [10, 15, 20])

        # Verify cache exists
        self.assertTrue(hasattr(profile, '_cached_sections'))

        # Second call should use cache
        sections2 = profile.get_sections()
        self.assertIs(sections1, sections2)

    def test_cache_invalidation_on_save(self):
        """Test cache is cleared when sections_data changes"""
        profile = WallProfile.objects.create(**self.profile_data)
        _ = profile.get_sections()  # Populate cache

        profile.sections_data = '5 10 15 20'
        profile.save()

        # Cache should be cleared
        self.assertFalse(hasattr(profile, '_cached_sections'))

        new_sections = profile.get_sections()
        self.assertEqual(new_sections, [5, 10, 15, 20])

    def test_get_sections_invalid_data(self):
        """Test get_sections handles invalid data gracefully"""
        profile = WallProfile.objects.create(sections_data='invalid data')
        sections = profile.get_sections()
        self.assertEqual(sections, [])

    def test_profile_string_representation(self):
        """Test string representation of profile"""
        profile = WallProfile.objects.create(name='Test Name', sections_data='10 15')
        self.assertEqual(str(profile), 'Profile 1 - Test Name')

        profile.name = None
        self.assertEqual(str(profile), 'Profile 1 - Unnamed')

    def test_profile_ordering(self):
        """Test profiles are ordered by creation date descending"""
        profile1 = WallProfile.objects.create(sections_data='10')
        profile2 = WallProfile.objects.create(sections_data='15')

        profiles = list(WallProfile.objects.all())
        self.assertEqual(profiles[0], profile2)
        self.assertEqual(profiles[1], profile1)


class WallSectionModelTest(TestCase, QueryCountMixin):
    def setUp(self):
        self.profile = WallProfile.objects.create(
            sections_data='10 15 20',
            num_teams=None
        )

    def test_create_wall_section(self):
        """Test wall section creation"""
        section = WallSection.objects.create(
            profile=self.profile,
            initial_height=10,
            current_height=10,
            section_index=0
        )

        self.assertEqual(section.profile, self.profile)
        self.assertEqual(section.initial_height, 10)
        self.assertEqual(section.current_height, 10)
        self.assertEqual(section.section_index, 0)

    def test_add_height_below_target(self):
        """Test adding height below target"""
        section = WallSection.objects.create(
            profile=self.profile,
            initial_height=10,
            current_height=10,
            section_index=0
        )

        # Add height below target
        result = section.add_height(5)
        self.assertFalse(result)
        self.assertEqual(section.current_height, 15)

    def test_add_height_to_reach_target(self):
        """Test adding height to reach target"""
        section = WallSection.objects.create(
            profile=self.profile,
            initial_height=10,
            current_height=10,
            section_index=0
        )

        # Add height to reach target
        result = section.add_height(20)
        self.assertTrue(result)
        self.assertEqual(section.current_height, 30)

    def test_add_height_exceeding_target(self):
        """Test adding height beyond target caps at target"""
        section = WallSection.objects.create(
            profile=self.profile,
            initial_height=10,
            current_height=10,
            section_index=0
        )

        # Try to exceed target
        result = section.add_height(25)
        self.assertTrue(result)
        self.assertEqual(section.current_height, 30)  # Should cap at 30

    def test_get_remaining_height(self):
        """Test remaining height calculation"""
        section = WallSection.objects.create(
            profile=self.profile,
            initial_height=10,
            current_height=15,
            section_index=0
        )

        remaining = section.get_remaining_height()
        self.assertEqual(remaining, 15)

        # Test when at target
        section.current_height = 30
        section.save()
        remaining = section.get_remaining_height()
        self.assertEqual(remaining, 0)

    def test_is_completed(self):
        """Test completion status"""
        section = WallSection.objects.create(
            profile=self.profile,
            initial_height=10,
            current_height=15,
            section_index=0
        )

        self.assertFalse(section.is_completed())

        section.current_height = 30
        section.save()
        self.assertTrue(section.is_completed())

    def test_section_string_representation(self):
        """Test string representation of section"""
        section = WallSection.objects.create(
            profile=self.profile,
            initial_height=10,
            current_height=10,
            section_index=2
        )

        self.assertEqual(str(section), f'Section 2 of Profile {self.profile.id}')

    def test_section_unique_together_constraint(self):
        """Test unique together constraint for profile and section_index"""
        WallSection.objects.create(
            profile=self.profile,
            initial_height=10,
            current_height=10,
            section_index=0
        )

        # Should raise error when creating duplicate
        with self.assertRaises(Exception):  # Django will raise IntegrityError
            WallSection.objects.create(
                profile=self.profile,
                initial_height=15,
                current_height=15,
                section_index=0
            )

    def test_section_ordering(self):
        """Test sections are ordered by section_index"""
        section2 = WallSection.objects.create(
            profile=self.profile,
            initial_height=15,
            current_height=15,
            section_index=2
        )
        section0 = WallSection.objects.create(
            profile=self.profile,
            initial_height=10,
            current_height=10,
            section_index=0
        )
        section1 = WallSection.objects.create(
            profile=self.profile,
            initial_height=20,
            current_height=20,
            section_index=1
        )

        sections = list(WallSection.objects.all())
        self.assertEqual(sections[0], section0)
        self.assertEqual(sections[1], section1)
        self.assertEqual(sections[2], section2)


class DailyProgressModelTest(TestCase, QueryCountMixin):
    def setUp(self):
        self.profile = WallProfile.objects.create(sections_data='10 15 20')

    def test_create_daily_progress(self):
        """Test daily progress creation"""
        progress = DailyProgress.objects.create(
            profile=self.profile,
            day=1,
            ice_used=585,
            sections_worked=3,
            sections_completed=0,
            active_teams=3
        )

        self.assertEqual(progress.profile, self.profile)
        self.assertEqual(progress.day, 1)
        self.assertEqual(progress.ice_used, 585)

    def test_daily_progress_string_representation(self):
        """Test string representation of daily progress"""
        progress = DailyProgress.objects.create(
            profile=self.profile,
            day=1,
            ice_used=585
        )

        self.assertEqual(str(progress), f'Day 1 - Profile {self.profile.id}')

    def test_daily_progress_unique_together_constraint(self):
        """Test unique together constraint for profile and day"""
        DailyProgress.objects.create(
            profile=self.profile,
            day=1,
            ice_used=585
        )

        # Should raise error when creating duplicate
        with self.assertRaises(Exception):  # Django will raise IntegrityError
            DailyProgress.objects.create(
                profile=self.profile,
                day=1,
                ice_used=600
            )

    def test_daily_progress_ordering(self):
        """Test daily progress is ordered by profile then day"""
        # Create profiles with specific IDs to ensure ordering
        profile1 = WallProfile.objects.create(sections_data='10')
        profile2 = WallProfile.objects.create(sections_data='15')

        # Create progress records
        progress1 = DailyProgress.objects.create(profile=profile1, day=1, ice_used=100)
        progress2 = DailyProgress.objects.create(profile=profile1, day=2, ice_used=200)
        progress3 = DailyProgress.objects.create(profile=profile2, day=1, ice_used=300)

        progress_records = list(DailyProgress.objects.all())

        # Check ordering: should be ordered by profile ID, then day
        if profile1.id < profile2.id:
            self.assertEqual(progress_records[0], progress1)
            self.assertEqual(progress_records[1], progress2)
            self.assertEqual(progress_records[2], progress3)
        else:
            self.assertEqual(progress_records[0], progress3)
            self.assertEqual(progress_records[1], progress1)
            self.assertEqual(progress_records[2], progress2)


class TeamActivityModelTest(TestCase, QueryCountMixin):
    def setUp(self):
        self.profile = WallProfile.objects.create(sections_data='10 15 20')

    def test_create_team_activity(self):
        """Test team activity creation"""
        # Create a section to reference
        section = WallSection.objects.create(
            profile=self.profile,
            initial_height=10,
            current_height=10,
            section_index=0
        )

        activity = TeamActivity.objects.create(
            profile=self.profile,
            team_id=1,
            day=1,
            action='working',
            section=section
        )

        self.assertEqual(activity.profile, self.profile)
        self.assertEqual(activity.team_id, 1)
        self.assertEqual(activity.day, 1)
        self.assertEqual(activity.action, 'working')
        self.assertEqual(activity.section, section)

    def test_team_activity_string_representation(self):
        """Test string representation of team activity"""
        activity = TeamActivity.objects.create(
            profile=self.profile,
            team_id=1,
            day=1,
            action='working'
        )

        self.assertEqual(str(activity), 'Team 1 working on Day 1')

    def test_team_activity_choices(self):
        """Test action choices are enforced"""
        # Valid choice
        activity = TeamActivity.objects.create(
            profile=self.profile,
            team_id=1,
            day=1,
            action='relieved'
        )
        self.assertEqual(activity.action, 'relieved')

        # Invalid choice should raise error
        with self.assertRaises(ValidationError):
            activity = TeamActivity(
                profile=self.profile,
                team_id=1,
                day=1,
                action='invalid_action'
            )
            activity.full_clean()

    def test_team_activity_ordering(self):
        """Test team activities are ordered by timestamp descending"""
        activity1 = TeamActivity.objects.create(
            profile=self.profile,
            team_id=1,
            day=1,
            action='working'
        )
        activity2 = TeamActivity.objects.create(
            profile=self.profile,
            team_id=2,
            day=1,
            action='working'
        )

        activities = list(TeamActivity.objects.all())
        self.assertEqual(activities[0], activity2)  # More recent first
        self.assertEqual(activities[1], activity1)