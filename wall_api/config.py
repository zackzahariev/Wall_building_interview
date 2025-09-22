"""
Configuration constants for the Wall Construction API
"""
from django.conf import settings

# Wall construction parameters
WALL_TARGET_HEIGHT = getattr(settings, 'WALL_TARGET_HEIGHT', 30)
ICE_PER_FOOT = getattr(settings, 'ICE_PER_FOOT', 195)
COST_PER_CUBIC_YARD = getattr(settings, 'COST_PER_CUBIC_YARD', 1900)
MAX_SECTIONS_PER_PROFILE = getattr(settings, 'MAX_SECTIONS_PER_PROFILE', 2000)

# File upload settings
ALLOWED_FILE_EXTENSIONS = ['.txt', '.cfg', '.conf']
MAX_FILE_SIZE = 10 * 1024 * 1024  # 10MB

# Logging settings
TEAM_ACTIVITY_LOG_FILE = getattr(settings, 'TEAM_ACTIVITY_LOG_FILE', 'logs/team_activities.log')

# Simulation settings
SIMULATION_MAX_DAYS_SINGLE_PROFILE = getattr(settings, 'SIMULATION_MAX_DAYS_SINGLE_PROFILE', 100)
SIMULATION_MAX_DAYS_MULTI_PROFILE = getattr(settings, 'SIMULATION_MAX_DAYS_MULTI_PROFILE', 1000)
SIMULATION_DAY_DURATION = getattr(settings, 'SIMULATION_DAY_DURATION', 0.1)  # seconds