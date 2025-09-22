from django.test import TestCase
import unittest
from django.core.management import call_command
from django.db import transaction
from django.urls import reverse
from rest_framework.test import APIClient
from wall_api.models import WallProfile, TeamActivity, DailyProgress, WallSection
from wall_api.services import WallSimulationService
from wall_api.test_utils import create_test_profile, assert_team_distribution
import threading
import time
import tempfile
import os


@unittest.skip("SQLite doesn't support concurrent writes well")
class MultithreadingIntegrationTest(TestCase):
    """Integration tests for multithreading functionality"""

    def setUp(self):
        # Clear any existing data
        WallProfile.objects.all().delete()

        # Use faster settings for tests
        from django.conf import settings
        if not hasattr(settings, 'SIMULATION_DAY_DURATION'):
            settings.SIMULATION_DAY_DURATION = 0.001

    def test_concurrent_profile_creation(self):
        """Test creating multiple profiles concurrently"""
        profiles_data = [
            {'name': 'Concurrent Profile 1', 'sections_data': '10 15', 'num_teams': 2},
            {'name': 'Concurrent Profile 2', 'sections_data': '20 25', 'num_teams': 2},
            {'name': 'Concurrent Profile 3', 'sections_data': '5 10 15', 'num_teams': 2},
        ]

        profiles = []
        errors = []

        def create_profile(data):
            try:
                profile = WallSimulationService.create_profile(**data)
                profiles.append(profile)
            except Exception as e:
                errors.append(str(e))

        # Create threads for concurrent creation
        threads = []
        for data in profiles_data:
            thread = threading.Thread(target=create_profile, args=(data,))
            threads.append(thread)
            thread.start()

        # Wait for all threads to complete
        for thread in threads:
            thread.join(timeout=30)  # 30 second timeout

        # Verify all profiles were created successfully
        self.assertEqual(len(errors), 0, f"Errors occurred: {errors}")
        self.assertEqual(len(profiles), 3)

        # Verify each profile has correct data
        for i, (profile, data) in enumerate(zip(profiles, profiles_data)):
            self.assertEqual(profile.name, data['name'])
            self.assertEqual(profile.get_sections(), [int(x) for x in data['sections_data'].split()])
            self.assertEqual(profile.num_teams, data['num_teams'])
            self.assertGreater(profile.daily_progress.count(), 0)
            self.assertGreater(profile.team_activities.count(), 0)

    def test_cross_profile_team_sharing(self):
        """Test that teams are properly shared across profiles"""
        profiles_data = [
            {'name': 'Cross Profile 1', 'sections_data': '10 15 20'},
            {'name': 'Cross Profile 2', 'sections_data': '25 30'},
            {'name': 'Cross Profile 3', 'sections_data': '5 10 15 20'},
        ]

        profiles = WallSimulationService.create_profiles_cross_thread(
            profiles_data=profiles_data,
            num_teams=3
        )

        # Verify all profiles were created
        self.assertEqual(len(profiles), 3)

        # Verify team sharing
        all_team_ids = set()
        profiles_team_count = {}

        for profile in profiles:
            team_ids = set(activity.team_id for activity in profile.team_activities.all())
            all_team_ids.update(team_ids)
            profiles_team_count[profile.id] = len(team_ids)

            # Verify each profile has activities
            self.assertGreater(profile.team_activities.count(), 0)
            self.assertGreater(profile.daily_progress.count(), 0)

        # Should have exactly 3 unique teams
        self.assertEqual(len(all_team_ids), 3, f"Expected 3 teams, got {len(all_team_ids)}: {all_team_ids}")

        # Verify teams worked on multiple profiles
        for team_id in all_team_ids:
            profiles_worked = set()
            for profile in profiles:
                if profile.team_activities.filter(team_id=team_id).exists():
                    profiles_worked.add(profile.id)

            # Each team should have worked on at least 2 profiles (with 3 profiles and 3 teams)
            self.assertGreaterEqual(len(profiles_worked), 2,
                                   f"Team {team_id} only worked on {len(profiles_worked)} profiles")

    def test_simulation_performance_under_load(self):
        """Test simulation performance with large datasets"""
        # Create a large wall profile
        large_sections = ' '.join(str(i % 30) for i in range(100))  # 100 sections

        start_time = time.time()

        profile = WallSimulationService.create_profile(
            name='Large Profile Test',
            sections_data=large_sections,
            num_teams=10
        )

        end_time = time.time()
        duration = end_time - start_time

        # Verify completion within reasonable time (adjusted for test speed)
        self.assertLess(duration, 10, f"Simulation took {duration:.2f} seconds, expected < 10")

        # Verify all sections were processed
        self.assertEqual(profile.sections.count(), 100)

        # Verify all sections are completed
        completed_sections = sum(1 for section in profile.sections.all() if section.is_completed())
        self.assertEqual(completed_sections, 100,
                        f"Expected 100 completed sections, got {completed_sections}")

        # Verify activities were created
        self.assertGreater(profile.team_activities.count(), 0)
        self.assertGreater(profile.daily_progress.count(), 0)

    def test_team_load_distribution(self):
        """Test that work is distributed evenly among teams"""
        # Create a profile with many sections and few teams
        sections_data = ' '.join(['10'] * 20)  # 20 sections of height 10
        profile = WallSimulationService.create_profile(
            name='Load Distribution Test',
            sections_data=sections_data,
            num_teams=4
        )

        # Analyze team workload
        team_workload = {}
        for activity in profile.team_activities.filter(action='working'):
            team_id = activity.team_id
            if team_id not in team_workload:
                team_workload[team_id] = 0
            team_workload[team_id] += 1

        # Verify we have the expected number of teams
        self.assertEqual(len(team_workload), 4)

        # Verify work is somewhat distributed (no team is idle)
        for team_id, workload in team_workload.items():
            self.assertGreater(workload, 0, f"Team {team_id} had no work")

        # Check distribution is reasonable (with 20 sections and 4 teams)
        # Teams should have roughly similar workloads (allowing for variance)
        avg_workload = sum(team_workload.values()) / len(team_workload)
        for team_id, workload in team_workload.items():
            # Allow ±50% variance from average
            self.assertGreaterEqual(workload, avg_workload * 0.5,
                                  f"Team {team_id} workload {workload} is too low (avg: {avg_workload})")
            self.assertLessEqual(workload, avg_workload * 1.5,
                               f"Team {team_id} workload {workload} is too high (avg: {avg_workload})")

    def test_database_transaction_isolation(self):
        """Test that concurrent operations don't corrupt data"""
        def create_profile_in_transaction(profile_data):
            """Create profile within its own transaction"""
            try:
                with transaction.atomic():
                    profile = WallSimulationService.create_profile(**profile_data)
                    # Small delay to increase chance of race conditions
                    time.sleep(0.001)
                    return profile
            except Exception as e:
                return None

        profiles_data = [
            {'name': 'Transaction Test 1', 'sections_data': '10 15', 'num_teams': 2},
            {'name': 'Transaction Test 2', 'sections_data': '20 25', 'num_teams': 2},
            {'name': 'Transaction Test 3', 'sections_data': '5 10 15', 'num_teams': 2},
        ]

        profiles = []

        # Create profiles concurrently
        threads = []
        for data in profiles_data:
            thread = threading.Thread(
                target=lambda p, d: p.append(create_profile_in_transaction(d)),
                args=(profiles, data)
            )
            threads.append(thread)
            thread.start()

        # Wait for completion
        for thread in threads:
            thread.join(timeout=30)

        # Verify all profiles created successfully
        successful_profiles = [p for p in profiles if p is not None]
        self.assertEqual(len(successful_profiles), 3)

        # Verify data integrity
        for profile in successful_profiles:
            self.assertEqual(profile.sections.count(), len(profile.get_sections()))
            self.assertEqual(
                profile.team_activities.count(),
                TeamActivity.objects.filter(profile=profile).count()
            )

    def test_api_concurrent_requests(self):
        """Test that the API handles concurrent requests correctly"""
        client = APIClient()

        # Test data for concurrent requests
        request_data = [
            {
                'name': f'Concurrent API {i}',
                'sections_data': '10 15 20',
                'num_teams': 2
            }
            for i in range(5)
        ]

        results = []
        errors = []

        def make_request(data):
            try:
                response = client.post('/api/profiles/', data, format='json')
                results.append(response)
                if response.status_code != 201:
                    errors.append(f"Status {response.status_code}: {response.data}")
            except Exception as e:
                errors.append(str(e))

        # Make concurrent requests
        threads = []
        for data in request_data:
            thread = threading.Thread(target=make_request, args=(data,))
            threads.append(thread)
            thread.start()

        # Wait for all requests
        for thread in threads:
            thread.join(timeout=30)

        # Verify results
        self.assertEqual(len(errors), 0, f"Errors occurred: {errors}")
        self.assertEqual(len(results), 5)

        # All requests should succeed
        for response in results:
            self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        # Verify all profiles were created
        self.assertEqual(WallProfile.objects.count(), 5)

    def test_file_upload_with_cross_profile_threading(self):
        """Test file upload functionality with cross-profile threading"""
        # Create test file with multiple profiles
        file_content = b"10 15 20\n5 10 15\n20 25 30\n10 10 10 10"

        with tempfile.NamedTemporaryFile(mode='wb', suffix='.txt', delete=False) as f:
            f.write(file_content)
            temp_file_path = f.name

        try:
            with open(temp_file_path, 'rb') as upload_file:
                client = APIClient()
                url = reverse('wallprofile-load')
                response = client.post(url, {'file': upload_file, 'num_teams': 3})

            self.assertEqual(response.status_code, status.HTTP_201_CREATED)
            self.assertEqual(len(response.data), 4)  # 4 profiles created

            # Verify cross-profile team sharing
            all_team_ids = set()
            profile_ids = []

            for profile_data in response.data:
                profile = WallProfile.objects.get(id=profile_data['id'])
                profile_ids.append(profile.id)

                team_ids = set(
                    activity.team_id
                    for activity in profile.team_activities.all()
                )
                all_team_ids.update(team_ids)

                # Verify profile has activities
                self.assertGreater(profile.team_activities.count(), 0)
                self.assertGreater(profile.daily_progress.count(), 0)

            # Should have exactly 3 teams
            self.assertEqual(len(all_team_ids), 3)

            # Verify teams worked across profiles
            for team_id in all_team_ids:
                profiles_with_team = WallProfile.objects.filter(
                    team_activities__team_id=team_id
                ).distinct()
                # Each team should work on multiple profiles
                self.assertGreater(profiles_with_team.count(), 1,
                                 f"Team {team_id} only worked on {profiles_with_team.count()} profile(s)")

        finally:
            os.unlink(temp_file_path)

    def test_simulation_with_varying_section_heights(self):
        """Test simulation with different section heights"""
        # Mix of small, medium, and large heights
        sections_data = '5 10 15 20 25 30'
        profile = WallSimulationService.create_profile(
            name='Varying Heights Test',
            sections_data=sections_data,
            num_teams=3
        )

        # Verify all sections were processed correctly
        for section in profile.sections.all():
            self.assertTrue(section.is_completed())
            self.assertEqual(section.current_height, 30)

        # Verify simulation took appropriate number of days
        max_days_needed = max(30 - int(h) for h in sections_data.split())
        simulation_days = profile.daily_progress.count()
        self.assertGreaterEqual(simulation_days, max_days_needed)

    def test_resource_cleanup(self):
        """Test that resources are properly cleaned up after simulation"""
        profile = WallSimulationService.create_profile(
            name='Resource Cleanup Test',
            sections_data='10 15 20',
            num_teams=2
        )

        # Verify no threads are left running
        # This is hard to test directly, but we can check for proper completion
        self.assertTrue(all(s.is_completed() for s in profile.sections.all()))

        # Verify all expected data is present
        self.assertEqual(profile.sections.count(), 3)
        self.assertGreater(profile.team_activities.count(), 0)
        self.assertGreater(profile.daily_progress.count(), 0)

        # Verify no orphaned data
        # All team activities should belong to existing profiles
        orphaned_activities = TeamActivity.objects.exclude(
            profile__in=WallProfile.objects.all()
        ).count()
        self.assertEqual(orphaned_activities, 0)

    def test_error_handling_during_simulation(self):
        """Test error handling when simulation encounters issues"""
        # Test with invalid data that should be caught by validation
        with self.assertRaises(ValidationError):
            WallSimulationService.create_profile(
                name='Error Test',
                sections_data='invalid data',
                num_teams=2
            )

        # Verify no partial data was created
        self.assertEqual(WallProfile.objects.count(), 0)


@unittest.skip("Performance tests require PostgreSQL")
class DatabasePerformanceTest(TestCase):
    """Test database performance with the new indexes"""

    def setUp(self):
        # Create test data
        for i in range(10):
            create_test_profile(
                sections_data=' '.join(str(j % 30) for j in range(10)),
                num_teams=2 if i % 2 == 0 else None
            )

    def test_profile_query_performance(self):
        """Test that profile queries use indexes efficiently"""
        from django.test.utils import override_settings
        from django.db import connection

        # Enable query logging
        with self.assertNumQueries(1):
            # Should use index on created_at
            profiles = list(WallProfile.objects.order_by('-created_at')[:5])
            self.assertEqual(len(profiles), 5)

    def test_daily_progress_query_performance(self):
        """Test daily progress queries use indexes"""
        from django.db import connection

        # Get a profile
        profile = WallProfile.objects.first()

        with self.assertNumQueries(1):
            # Should use index on profile, day
            progress = list(DailyProgress.objects.filter(
                profile=profile,
                day__lte=5
            ))

    def test_team_activity_query_performance(self):
        """Test team activity queries use indexes"""
        from django.db import connection

        # Get a profile
        profile = WallProfile.objects.first()

        with self.assertNumQueries(1):
            # Should use index on profile, day
            activities = list(TeamActivity.objects.filter(
                profile=profile,
                day=1
            ))