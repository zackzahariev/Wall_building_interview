"""
Business logic services for the Wall Construction API

This module provides core services for managing wall construction simulations, including:
- Wall profile creation and simulation management
- Multi-threaded construction team coordination
- Cross-profile team management
- File processing for wall configurations
- Cost and resource calculations
- Team activity logging and monitoring

The module supports both single-profile and multi-profile simulations with configurable
numbers of construction teams. It handles concurrent operations using threading and
provides comprehensive logging of team activities and construction progress.
"""
import threading
import queue
import logging
from datetime import datetime
from typing import List, Dict, Optional, Tuple
from collections import defaultdict
from django.db import transaction
from django.core.exceptions import ValidationError
from .models import WallProfile, WallSection, DailyProgress, TeamActivity
from .config import (
    WALL_TARGET_HEIGHT, ICE_PER_FOOT, COST_PER_CUBIC_YARD,
    MAX_SECTIONS_PER_PROFILE, TEAM_ACTIVITY_LOG_FILE,
    SIMULATION_MAX_DAYS_SINGLE_PROFILE, SIMULATION_MAX_DAYS_MULTI_PROFILE,
    SIMULATION_DAY_DURATION
)
from .validators import SectionDataValidator
from .logging_config import setup_team_logger
from .exceptions import SimulationTimeoutError

# Set up team activity logger
team_logger = setup_team_logger()
logger = logging.getLogger(__name__)


class DatabaseRetryMixin:
    """Mixin class providing database retry functionality for SQLite lock handling.

    This mixin provides retry logic for database operations that may fail due to
    SQLite database locks in multi-threaded environments. It's particularly useful
    for TeamActivity creation when multiple threads are accessing the database
    concurrently.

    Main responsibilities:
    - Retry database operations with exponential backoff
    - Handle SQLite OperationalError for locked tables
    - Provide reliable database access in concurrent scenarios

    Patterns used:
    - Exponential backoff retry strategy
    - Specific SQLite error detection
    - Configurable retry parameters
    """

    def _create_activity_with_retry(self, profile: 'WallProfile', team_id: int, day: int, action: str, section: Optional['WallSection'] = None) -> 'TeamActivity':
        """Create TeamActivity with retry logic for database locks"""
        import sqlite3
        import time

        max_retries = 5
        delay = 0.05

        for attempt in range(max_retries):
            try:
                return TeamActivity.objects.create(
                    profile=profile,
                    team_id=team_id,
                    day=day,
                    action=action,
                    section=section
                )
            except sqlite3.OperationalError as e:
                if "database table is locked" in str(e) and attempt < max_retries - 1:
                    time.sleep(delay)
                    continue
                raise
            except Exception as e:
                raise






class WallSimulationService:
    """Service for simulating wall construction progress.

    This service handles the creation and simulation of wall profiles, supporting
    both unlimited teams (one per section) and limited team scenarios. It provides
    methods for single profile creation and cross-profile team management.

    Main responsibilities:
    - Create wall profiles with validation
    - Simulate construction progress
    - Manage team allocation strategies
    - Handle both single and multi-profile scenarios

    Patterns used:
    - Static methods for stateless operations
    - Delegation to specialized team managers
    - Bulk database operations for performance
    """

    @staticmethod
    def create_profile(name: str = None, sections_data: str = None, num_teams: int = None) -> WallProfile:
        """Create a new wall profile and simulate construction"""
        if not sections_data:
            raise ValidationError("Sections data is required")

        # Validate sections
        heights = SectionDataValidator.validate_sections_data(sections_data)

        # Create profile
        profile = WallProfile.objects.create(
            name=name,
            sections_data=sections_data,
            num_teams=num_teams
        )

        # Create wall sections
        sections = []
        for idx, height in enumerate(heights):
            section = WallSection(
                profile=profile,
                initial_height=height,
                current_height=height,
                section_index=idx
            )
            sections.append(section)

        try:
            WallSection.objects.bulk_create(sections)
        except Exception as e:
            # If bulk_create fails, delete the profile and re-raise
            profile.delete()
            raise Exception(f"Failed to create wall sections: {str(e)}")

        # Run simulation
        if num_teams is None:
            WallSimulationService._simulate_unlimited_teams(profile)
        else:
            # Use the multi-threaded TeamManager
            manager = TeamManager(profile, num_teams)
            manager.run_simulation()

        return profile

    @staticmethod
    def create_profiles_cross_thread(profiles_data: list, num_teams: int = None) -> List[WallProfile]:
        """Create multiple wall profiles with cross-profile team management"""
        if not profiles_data:
            raise ValidationError("Profiles data is required")

        created_profiles = []

        if num_teams is None:
            # Create each profile independently with unlimited teams
            for profile_data in profiles_data:
                profile = WallSimulationService.create_profile(
                    name=profile_data.get('name'),
                    sections_data=profile_data['sections_data'],
                    num_teams=None
                )
                created_profiles.append(profile)
        else:
            from django.db import transaction

            # Use GlobalTeamManager for cross-profile team management
            global_manager = GlobalTeamManager(num_teams)

            # Create all profiles first
            for profile_data in profiles_data:
                # Validate sections
                heights = SectionDataValidator.validate_sections_data(profile_data['sections_data'])

                try:
                    # Use transaction to ensure profile and sections are created atomically
                    with transaction.atomic():
                        # Create profile
                        profile = WallProfile.objects.create(
                            name=profile_data.get('name'),
                            sections_data=profile_data['sections_data'],
                            num_teams=num_teams
                        )

                        # Create wall sections
                        sections = []
                        for idx, height in enumerate(heights):
                            section = WallSection(
                                profile=profile,
                                initial_height=height,
                                current_height=height,
                                section_index=idx
                            )
                            sections.append(section)

                        try:
                            WallSection.objects.bulk_create(sections)
                        except Exception as e:
                            # If bulk_create fails, the transaction will rollback
                            raise Exception(f"Failed to create wall sections for profile {profile_data.get('name', 'unknown')}: {str(e)}")

                        created_profiles.append(profile)

                        # Add profile to global manager
                        global_manager.add_profile(profile)

                except Exception as e:
                    # If profile creation fails, clean up any partially created data
                    # and continue with next profile
                    logger.error(f"Failed to create profile {profile_data.get('name', 'unknown')}: {str(e)}")
                    continue

            # Only run simulation if at least one profile was created successfully
            if created_profiles:
                global_manager.run_simulation()

        return created_profiles

    @staticmethod
    def _simulate_unlimited_teams(profile: WallProfile):
        """Simulate construction with unlimited teams (one per section)"""
        sections = list(profile.sections.all())
        day = 0

        while True:
            day += 1
            ice_used = 0
            sections_worked = 0
            sections_completed = 0

            # Each section progresses independently
            for section in sections:
                if not section.is_completed():
                    sections_worked += 1
                    # Each team adds 1 foot per day
                    if section.add_height(1):
                        sections_completed += 1
                    ice_used += ICE_PER_FOOT

            # Record daily progress
            DailyProgress.objects.create(
                profile=profile,
                day=day,
                ice_used=ice_used,
                sections_worked=sections_worked,
                sections_completed=sections_completed,
                active_teams=sections_worked
            )

            # Check if all sections are complete
            if all(section.is_completed() for section in sections):
                break


class BaseTeamManager:
    """Base class for team managers with common functionality.

    Provides common functionality for managing construction teams across different
    simulation scenarios. This base class handles team coordination, statistics
    collection, and simulation lifecycle management.

    Main responsibilities:
    - Initialize and manage construction teams
    - Collect daily statistics from all teams
    - Coordinate team start and stop operations
    - Monitor simulation completion status

    Patterns used:
    - Template method pattern for simulation workflow
    - Thread-safe operations using locks
    - Observer pattern for team monitoring
    """

    def __init__(self, num_teams: int):
        self.num_teams = num_teams
        self.teams = []
        self.lock = threading.Lock()
        self.day = 0
        self.logger = team_logger
        self.completed = False

    def _collect_daily_stats(self) -> Tuple[int, int, int]:
        """Collect daily statistics from all teams"""
        daily_ice = 0
        daily_sections = 0
        daily_completed = 0

        with self.lock:
            for team in self.teams:
                daily_ice += team.daily_ice
                daily_sections += team.sections_worked_today
                daily_completed += team.sections_completed_today

                # Reset daily counters
                team.daily_ice = 0
                team.sections_worked_today = 0
                team.sections_completed_today = 0

        return daily_ice, daily_sections, daily_completed

    def _stop_all_teams(self) -> None:
        """Stop all team threads"""
        for team in self.teams:
            team.stop()
            team.join()

    def _check_simulation_complete(self) -> bool:
        """Check if simulation is complete"""
        return (hasattr(self, 'job_queue') and self.job_queue.empty() and
                all(team.current_job is None and team.status == 'idle' for team in self.teams))


class TeamManager(BaseTeamManager):
    """Manages multiple construction teams for limited team simulation.

    Handles single-profile simulations with a limited number of construction teams.
    Uses a job queue to distribute work among teams and manages the simulation
    lifecycle for a single wall profile.

    Main responsibilities:
    - Create and coordinate construction teams
    - Manage job queue for work distribution
    - Track daily progress and statistics
    - Handle simulation lifecycle and completion

    Patterns used:
    - Producer-consumer pattern with job queue
    - Thread synchronization with locks
    - Daily progress tracking and reporting
    """

    def __init__(self, profile: 'WallProfile', num_teams: int) -> None:
        super().__init__(num_teams)
        self.profile = profile
        self.sections = list(profile.sections.all())
        self.job_queue = queue.Queue()

        # Initialize job queue with incomplete sections (one job per section)
        for section in self.sections:
            if not section.is_completed():
                # Add section as a single job with remaining height to track
                self.job_queue.put({
                    'section': section,
                    'remaining_height': section.get_remaining_height()
                })

    def run_simulation(self) -> None:
        """Run the multi-threaded simulation"""
        # Create teams
        for i in range(self.num_teams):
            team = ConstructionTeam(i + 1, self.job_queue, self.lock, self.profile, self)
            self.teams.append(team)
            team.start()

        # Simulate day by day
        max_days = SIMULATION_MAX_DAYS_SINGLE_PROFILE
        while not self.completed and self.day < max_days:  # Safety limit
            with self.lock:
                self.day += 1
                current_day = self.day

            # Wait for teams to work for this "day"
            threading.Event().wait(SIMULATION_DAY_DURATION)  # Simulate a day

            # Check if any work was done today
            daily_ice, daily_sections, daily_completed = self._collect_daily_stats()

            # Record progress
            DailyProgress.objects.create(
                profile=self.profile,
                day=current_day,
                ice_used=daily_ice,
                sections_worked=daily_sections,
                sections_completed=daily_completed,
                active_teams=self.num_teams if not self.job_queue.empty() else 0
            )

            # Check if simulation is complete
            if self._check_simulation_complete():
                with self.lock:
                    self.completed = True
                break

        # Stop all teams
        self._stop_all_teams()


class GlobalTeamManager(BaseTeamManager):
    """Manages construction teams across all profiles with a global job queue.

    Coordinates construction teams across multiple wall profiles using a centralized
    job queue. This enables efficient resource utilization across different projects
    and provides comprehensive cross-profile simulation capabilities.

    Main responsibilities:
    - Manage global job queue for multiple profiles
    - Coordinate teams across different wall projects
    - Track progress per profile and overall
    - Handle cross-profile team assignment and monitoring

    Patterns used:
    - Global resource pool pattern
    - Cross-profile work distribution
    - Aggregated progress tracking
    - Centralized team coordination
    """

    def __init__(self, num_teams: int) -> None:
        super().__init__(num_teams)
        self.job_queue = queue.Queue()
        self.profiles = []  # Track all profiles being worked on

    def add_profile(self, profile: 'WallProfile') -> None:
        """Add a profile's sections to the global job queue"""
        self.profiles.append(profile)

        # Add all incomplete sections to the job queue
        for section in profile.sections.all():
            if not section.is_completed():
                self.job_queue.put({
                    'profile': profile,
                    'section': section,
                    'remaining_height': section.get_remaining_height()
                })
                self.logger.info(f"Added section {section.section_index} from profile {profile.id} to global queue")

    def run_simulation(self) -> None:
        """Run the multi-threaded simulation across all profiles"""
        # Create teams
        for i in range(self.num_teams):
            team = GlobalConstructionTeam(i + 1, self.job_queue, self.lock, self)
            self.teams.append(team)
            team.start()

        # Simulate day by day
        max_days = SIMULATION_MAX_DAYS_MULTI_PROFILE
        while not self.completed and self.day < max_days:  # Higher safety limit for multiple profiles
            with self.lock:
                self.day += 1
                current_day = self.day

            # Wait for teams to work for this "day"
            threading.Event().wait(SIMULATION_DAY_DURATION)  # Simulate a day

            # Check if any work was done today
            daily_ice, daily_sections, daily_completed = self._collect_daily_stats()
            profile_progress = {}

            # Track progress per profile
            with self.lock:
                for team in self.teams:
                    if team.current_profile:
                        if team.current_profile.id not in profile_progress:
                            profile_progress[team.current_profile.id] = {
                                'ice': 0,
                                'sections': 0,
                                'completed': 0
                            }
                        profile_progress[team.current_profile.id]['ice'] += team.daily_ice
                        profile_progress[team.current_profile.id]['sections'] += team.sections_worked_today
                        profile_progress[team.current_profile.id]['completed'] += team.sections_completed_today

            # Record progress for each profile
            for profile_id, progress in profile_progress.items():
                profile = next(p for p in self.profiles if p.id == profile_id)
                DailyProgress.objects.create(
                    profile=profile,
                    day=self.day,
                    ice_used=progress['ice'],
                    sections_worked=progress['sections'],
                    sections_completed=progress['completed'],
                    active_teams=sum(1 for team in self.teams if team.current_profile and team.current_profile.id == profile_id)
                )

            # Check if simulation is complete
            if self._check_simulation_complete():
                self.completed = True
                self.logger.info(f"Simulation completed after {self.day} days")
                break

        # Stop all teams
        self._stop_all_teams()


class GlobalConstructionTeam(threading.Thread, DatabaseRetryMixin):
    """Represents a construction team that can work across multiple profiles.

    A specialized construction team that can work on sections from different
    wall profiles. Inherits from Thread for concurrent execution and DatabaseRetryMixin
    for reliable database operations in multi-threaded environments.

    Main responsibilities:
    - Execute construction work on assigned sections
    - Work across multiple wall profiles
    - Track daily progress and resource usage
    - Handle team status and lifecycle management
    - Log activities with database retry capability

    Patterns used:
    - Thread-based concurrent execution
    - Worker pattern with job queue
    - Database retry for reliable operations
    - Status tracking and reporting
    """

    def __init__(self, team_id: int, job_queue: queue.Queue, lock: threading.Lock, manager: 'GlobalTeamManager') -> None:
        super().__init__()
        self.team_id = team_id
        self.job_queue = job_queue
        self.lock = lock
        self.manager = manager
        self.status = 'idle'
        self.current_job = None
        self.current_profile = None
        self.daily_ice = 0
        self.sections_worked_today = 0
        self.sections_completed_today = 0
        self.logger = team_logger
        self._stop_event = threading.Event()

    def run(self) -> None:
        """Main thread execution"""
        while not self._stop_event.is_set():
            try:
                # If no current job, get one from queue
                if self.current_job is None:
                    self.current_job = self.job_queue.get(timeout=0.1)
                    with self.lock:
                        self.current_profile = self.current_job['profile']
                        current_day = self.manager.day
                        self.logger.info(f"Day {current_day}: Team {self.team_id} assigned to section {self.current_job['section'].section_index} of profile {self.current_profile.id}")

                # Work on current section for one day
                with self.lock:
                    self.status = 'working'
                    current_day = self.manager.day
                    section = self.current_job['section']
                    profile = self.current_job['profile']

                    # Log activity with retry for database locks
                    self._create_activity_with_retry(
                        profile, self.team_id, current_day, 'working', section
                    )

                    # Work on section (add 1 foot)
                    # Note: section.add_height is atomic and handles race conditions
                    old_height = section.current_height
                    completed = section.add_height(1)

                    # Only count as work if height actually increased
                    if section.current_height > old_height:
                        self.daily_ice += ICE_PER_FOOT
                        self.sections_worked_today += 1
                        self.current_job['remaining_height'] -= 1

                        if completed and old_height < section.target_height:
                            self.sections_completed_today += 1
                            self.logger.info(f"Day {current_day}: Team {self.team_id} completed section {section.section_index} of profile {profile.id}")

                        # Check if section is complete
                        if self.current_job['remaining_height'] <= 0:
                            self.logger.info(f"Day {current_day}: Team {self.team_id} finished section {section.section_index} of profile {profile.id}, seeking new work")
                            self.job_queue.task_done()
                            self.current_job = None
                            self.current_profile = None
                    else:
                        # Section was already at target height, move to next job
                        self.logger.info(f"Day {current_day}: Team {self.team_id} found section {section.section_index} of profile {profile.id} already complete, seeking new work")
                        self.job_queue.task_done()
                        self.current_job = None
                        self.current_profile = None

            except queue.Empty:
                # No jobs available
                if self.status == 'working':
                    with self.lock:
                        self.status = 'idle'
                        current_day = self.manager.day
                        self.logger.info(f"Day {current_day}: Team {self.team_id} idle - no sections available")

                        # Log idle activity for the last profile worked on
                        if self.current_profile:
                            self._create_activity_with_retry(
                                self.current_profile, self.team_id, current_day, 'relieved'
                            )

                # Brief wait before checking queue again
                threading.Event().wait(0.01)

    def stop(self) -> None:
        """Stop the thread"""
        self._stop_event.set()


class ConstructionTeam(threading.Thread, DatabaseRetryMixin):
    """Represents a construction team.

    A basic construction team that works on sections within a single wall profile.
    Inherits from Thread for concurrent execution and DatabaseRetryMixin for reliable
    database operations in multi-threaded environments.

    Main responsibilities:
    - Execute construction work on assigned sections
    - Work within a single wall profile
    - Track daily progress and resource usage
    - Handle team status and lifecycle management
    - Log activities with database retry capability

    Patterns used:
    - Thread-based concurrent execution
    - Worker pattern with job queue
    - Database retry for reliable operations
    - Status tracking and reporting
    """

    def __init__(self, team_id: int, job_queue: queue.Queue, lock: threading.Lock, profile: 'WallProfile', manager: 'TeamManager') -> None:
        super().__init__()
        self.team_id = team_id
        self.job_queue = job_queue
        self.lock = lock
        self.profile = profile
        self.manager = manager
        self.status = 'idle'
        self.current_job = None
        self.daily_ice = 0
        self.sections_worked_today = 0
        self.sections_completed_today = 0
        self.logger = team_logger
        self._stop_event = threading.Event()

    def run(self) -> None:
        """Main thread execution"""
        while not self._stop_event.is_set():
            try:
                # If no current job, get one from queue
                if self.current_job is None:
                    self.current_job = self.job_queue.get(timeout=0.1)
                    with self.lock:
                        current_day = self.manager.day
                        self.logger.info(f"Day {current_day}: Team {self.team_id} assigned to section {self.current_job['section'].section_index}")

                # Work on current section for one day
                with self.lock:
                    self.status = 'working'
                    current_day = self.manager.day
                    section = self.current_job['section']

                    # Log activity with retry for database locks
                    self._create_activity_with_retry(
                        self.profile, self.team_id, current_day, 'working', section
                    )

                    # Work on section (add 1 foot)
                    # Note: section.add_height is atomic and handles race conditions
                    old_height = section.current_height
                    completed = section.add_height(1)

                    # Only count as work if height actually increased
                    if section.current_height > old_height:
                        self.daily_ice += ICE_PER_FOOT
                        self.sections_worked_today += 1
                        self.current_job['remaining_height'] -= 1

                        if completed and old_height < section.target_height:
                            self.sections_completed_today += 1
                            self.logger.info(f"Day {current_day}: Team {self.team_id} completed section {section.section_index}")

                        # Check if section is complete
                        if self.current_job['remaining_height'] <= 0:
                            self.logger.info(f"Day {current_day}: Team {self.team_id} finished section {section.section_index}, seeking new work")
                            self.job_queue.task_done()
                            self.current_job = None
                    else:
                        # Section was already at target height, move to next job
                        self.logger.info(f"Day {current_day}: Team {self.team_id} found section {section.section_index} already complete, seeking new work")
                        self.job_queue.task_done()
                        self.current_job = None

            except queue.Empty:
                # No jobs available
                if self.status == 'working':
                    with self.lock:
                        self.status = 'idle'
                        current_day = self.manager.day
                        self.logger.info(f"Day {current_day}: Team {self.team_id} idle - no sections available")

                        # Log idle activity with retry
                        self._create_activity_with_retry(
                            self.profile, self.team_id, current_day, 'relieved'
                        )

                # Brief wait before checking queue again
                threading.Event().wait(0.01)

    def stop(self) -> None:
        """Stop the thread"""
        self._stop_event.set()


class FileProcessingService:
    """Service for processing wall configuration files.

    Handles parsing and validation of wall configuration files containing section
    height data. Supports both single-profile and multi-profile file formats
    with comprehensive validation and error handling.

    Main responsibilities:
    - Parse configuration file content
    - Validate section height constraints
    - Support single and multi-profile formats
    - Handle file format validation and error reporting

    Patterns used:
    - Static methods for stateless operations
    - Comprehensive input validation
    - Error handling with descriptive messages
    - Format detection and processing
    """

    @staticmethod
    def parse_config_file(file_content: str) -> str:
        """Parse config file content and return sections_data string"""
        lines = file_content.strip().split('\n')
        heights = []

        for line in lines:
            line = line.strip()
            if line:
                # Parse space-separated heights
                line_heights = [int(h) for h in line.split() if h.strip()]
                heights.extend(line_heights)

        if not heights:
            raise ValidationError("No valid heights found in file")

        if len(heights) > MAX_SECTIONS_PER_PROFILE:
            raise ValidationError(f"File contains {len(heights)} sections, maximum {MAX_SECTIONS_PER_PROFILE} allowed")

        # Validate all heights
        for height in heights:
            if not 0 <= height <= 30:
                raise ValidationError(f"Height {height} is not between 0 and 30")

        return ' '.join(map(str, heights))

    @staticmethod
    def parse_config_file_multiple_profiles(file_content: str, filename: str = None) -> list:
        """Parse config file content and return list of profile data (one per line)"""
        lines = file_content.strip().split('\n')
        profiles = []

        for i, line in enumerate(lines):
            line = line.strip()
            if line:
                # Parse space-separated heights for this line
                heights = [int(h) for h in line.split() if h.strip()]

                if not heights:
                    continue  # Skip empty lines

                if len(heights) > MAX_SECTIONS_PER_PROFILE:
                    raise ValidationError(f"Line {i+1} contains {len(heights)} sections, maximum {MAX_SECTIONS_PER_PROFILE} allowed")

                # Validate all heights
                for height in heights:
                    if not 0 <= height <= 30:
                        raise ValidationError(f"Line {i+1}: Height {height} is not between 0 and 30")

                # Create profile data
                profiles.append({
                    'name': f"{filename or 'Profile'} - Line {i+1}",
                    'sections_data': ' '.join(map(str, heights))
                })

        if not profiles:
            raise ValidationError("No valid profiles found in file")

        return profiles


class CalculationService:
    """Service for cost and ice calculations.

    Provides calculation utilities for determining ice requirements, construction costs,
    and progress metrics. Handles both individual profile calculations and overall
    project statistics.

    Main responsibilities:
    - Calculate ice requirements for wall construction
    - Compute construction costs based on ice usage
    - Track daily and overall progress metrics
    - Generate cost overviews and summaries

    Patterns used:
    - Static methods for calculation operations
    - Database aggregation for statistics
    - Configurable calculation parameters
    - Flexible reporting options
    """

    @staticmethod
    def calculate_ice_for_height(height_feet: int) -> int:
        """Calculate ice needed for given height"""
        return height_feet * ICE_PER_FOOT

    @staticmethod
    def calculate_cost_for_ice(ice_cubic_yards: int) -> int:
        """Calculate cost for given ice volume"""
        return ice_cubic_yards * COST_PER_CUBIC_YARD

    @staticmethod
    def get_daily_ice_usage(profile: WallProfile, day: int) -> Dict:
        """Get ice usage for specific day"""
        try:
            progress = DailyProgress.objects.get(profile=profile, day=day)
            return {
                'day': str(day),
                'ice_amount': str(progress.ice_used)
            }
        except DailyProgress.DoesNotExist:
            return {
                'day': str(day),
                'ice_amount': '0'
            }

    @staticmethod
    def get_profile_cost_overview(profile: WallProfile, up_to_day: int = None) -> Dict:
        """Get cost overview for a profile"""
        queryset = DailyProgress.objects.filter(profile=profile)

        if up_to_day:
            queryset = queryset.filter(day__lte=up_to_day)

        total_ice = sum(p.ice_used for p in queryset)
        total_cost = CalculationService.calculate_cost_for_ice(total_ice)
        total_sections_completed = sum(p.sections_completed for p in queryset)
        days_worked = queryset.count()

        return {
            'day': str(up_to_day) if up_to_day else None,
            'profile_id': str(profile.id),
            'total_cost': f"{total_cost:,}",
            'total_ice_used': f"{total_ice:,}",
            'sections_completed': str(total_sections_completed),
            'days_worked': str(days_worked)
        }

    @staticmethod
    def get_overall_cost_overview(up_to_day: int = None) -> Dict:
        """Get overall cost across all profiles"""
        queryset = DailyProgress.objects.all()

        if up_to_day:
            queryset = queryset.filter(day__lte=up_to_day)

        total_ice = sum(p.ice_used for p in queryset)
        total_cost = CalculationService.calculate_cost_for_ice(total_ice)
        total_sections_completed = sum(p.sections_completed for p in queryset)
        profiles_worked = DailyProgress.objects.values('profile').distinct().count()

        return {
            'day': str(up_to_day) if up_to_day else None,
            'total_cost': f"{total_cost:,}",
            'total_ice_used': f"{total_ice:,}",
            'sections_completed': str(total_sections_completed),
            'profiles_worked': str(profiles_worked)
        }