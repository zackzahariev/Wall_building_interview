"""
Test settings for wall_project
"""
from .settings import *

# Custom test runner to suppress thread exceptions
TEST_RUNNER = 'wall_project.test_runner.QuietTestRunner'

# Testing settings
DEBUG = True
SECRET_KEY = 'test-secret-key-for-testing-only'
TESTING = True

# Use in-memory database for faster tests
DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': ':memory:',
    }
}

# Disable logging during tests
LOGGING = {
    'version': 1,
    'disable_existing_loggers': True,
    'handlers': {
        'null': {
            'class': 'logging.NullHandler',
        },
    },
    'loggers': {
        # Suppress all loggers
        '': {
            'handlers': ['null'],
            'level': 'CRITICAL',
            'propagate': False,
        },
        # Specifically suppress Django's database errors
        'django.db.backends': {
            'handlers': ['null'],
            'level': 'CRITICAL',
            'propagate': False,
        },
        # Suppress thread exceptions
        'threading': {
            'handlers': ['null'],
            'level': 'CRITICAL',
            'propagate': False,
        },
    },
    'root': {
        'handlers': ['null'],
        'level': 'CRITICAL',
    },
}

# Test-specific settings - faster simulation for tests
SIMULATION_DAY_DURATION = 0.001  # Much faster for tests
SIMULATION_MAX_DAYS_SINGLE_PROFILE = 50
SIMULATION_MAX_DAYS_MULTI_PROFILE = 100

# Email settings for tests
EMAIL_BACKEND = 'django.core.mail.backends.locmem.EmailBackend'

# Media and static files for tests
MEDIA_ROOT = '/tmp/test_media/'
STATIC_ROOT = '/tmp/test_static/'

# Disable CSRF for easier API testing
REST_FRAMEWORK = {
    **REST_FRAMEWORK,
    'DEFAULT_AUTHENTICATION_CLASSES': [],
    'DEFAULT_PERMISSION_CLASSES': [],
}