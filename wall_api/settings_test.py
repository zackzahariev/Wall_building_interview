from .settings import *

# Test settings optimized for SQLite
DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': ':memory:',  # In-memory for speed
        'OPTIONS': {
            'timeout': 20,  # Increase timeout for busy database
            'check_same_thread': False,  # Allow access from multiple threads
        },
        'TEST': {
            'NAME': ':memory:',
        }
    }
}

# Disable logging during tests for speed
LOGGING_CONFIG = None

# Faster settings for tests
SIMULATION_DAY_DURATION = 0.0001  # Much faster for tests

# Use a simpler password hasher for tests
PASSWORD_HASHERS = [
    'django.contrib.auth.hashers.MD5PasswordHasher',
]

# Disable migrations for faster tests
class DisableMigrations:
    def __contains__(self, item):
        return True

    def __getitem__(self, item):
        return None

MIGRATION_MODULES = DisableMigrations()