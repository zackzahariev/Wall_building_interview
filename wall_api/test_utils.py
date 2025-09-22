"""
Utility functions for testing wall_api
"""
from django.db import connection
from django.test import TestCase
from contextlib import contextmanager
import time
import threading
import sqlite3


class QueryCountMixin:
    """Mixin for counting database queries"""

    @contextmanager
    def assertNumQueries(self, num):
        """Context manager to assert number of queries executed"""
        initial_queries = len(connection.queries)
        yield
        executed = len(connection.queries) - initial_queries
        self.assertEqual(executed, num,
                        f"Expected {num} queries, executed {executed}")


def create_test_profile(sections_data, num_teams=None, name=None):
    """Utility function to create test profiles"""
    from wall_api.services import WallSimulationService

    return WallSimulationService.create_profile(
        name=name or f"Test Profile {sections_data}",
        sections_data=sections_data,
        num_teams=num_teams
    )


def wait_for_threads(threads, timeout=30):
    """Wait for all threads to complete with timeout"""
    start_time = time.time()

    for thread in threads:
        thread.join(timeout=timeout)
        if thread.is_alive():
            raise TimeoutError(f"Thread {thread.name} did not complete within {timeout} seconds")

    total_time = time.time() - start_time
    return total_time


def assert_team_distribution(test_case, profile, expected_teams):
    """Assert that a profile has the expected team distribution"""
    team_activities = profile.team_activities.all()
    team_ids = set(activity.team_id for activity in team_activities)

    test_case.assertEqual(len(team_ids), expected_teams,
                         f"Expected {expected_teams} teams, got {len(team_ids)}")

    # Verify each team worked on multiple sections
    for team_id in team_ids:
        sections_worked = set(
            activity.section.section_index
            for activity in team_activities
            if activity.team_id == team_id and activity.action == 'working' and activity.section is not None
        )
        test_case.assertGreater(len(sections_worked), 0,
                               f"Team {team_id} didn't work on any sections")


class ThreadingTestCase(TestCase):
    """Base test case that handles threading better"""

    def setUp(self):
        super().setUp()

        # Configure SQLite for each test
        if 'sqlite' in connection.settings_dict['ENGINE']:
            with connection.cursor() as cursor:
                # Enable better concurrency modes
                cursor.execute('PRAGMA journal_mode=WAL;')
                cursor.execute('PRAGMA synchronous=NORMAL;')
                cursor.execute('PRAGMA read_uncommitted=1;')
                cursor.execute('PRAGMA cache_size=10000;')
                cursor.execute('PRAGMA busy_timeout=5000;')  # 5 second timeout

    def tearDown(self):
        # Clean up any lingering threads
        for thread in threading.enumerate():
            if thread != threading.current_thread() and thread.is_alive():
                # Wait a bit for thread to finish
                thread.join(timeout=1.0)

        super().tearDown()


@contextmanager
def transaction_atomic_for_threading():
    """Context manager for atomic transactions in threading tests"""
    from django.db import transaction

    # Start a transaction
    transaction.set_autocommit(False)

    try:
        yield
        # Commit if successful
        transaction.commit()
    except Exception:
        # Rollback on error
        transaction.rollback()
        raise
    finally:
        # Reset autocommit
        transaction.set_autocommit(True)


def retry_on_db_lock(func, max_retries=3, delay=0.1):
    """Decorator to retry database operations on lock errors"""
    def wrapper(*args, **kwargs):
        for attempt in range(max_retries):
            try:
                return func(*args, **kwargs)
            except (sqlite3.OperationalError, Exception) as e:
                if "database table is locked" in str(e) and attempt < max_retries - 1:
                    time.sleep(delay)
                    continue
                raise
        return func(*args, **kwargs)

    return wrapper