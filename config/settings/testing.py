"""
Testing settings for Project Monitoring Platform.
"""
from .base import *

# Debug
DEBUG = True

# Use SQLite for faster tests
DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': ':memory:',
    }
}

# Disable migrations for faster tests
class DisableMigrations:
    def __contains__(self, item):
        return True
    def __getitem__(self, item):
        return None

MIGRATION_MODULES = DisableMigrations()

# Password hashing - use fast hasher for tests
PASSWORD_HASHERS = [
    'django.contrib.auth.hashers.MD5PasswordHasher',
]

# Email
EMAIL_BACKEND = 'django.core.mail.backends.locmem.EmailBackend'

# Cache
CACHES = {
    'default': {
        'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
    },
    'sessions': {
        'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
    },
}

# Celery - run eagerly
CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True
CELERY_BROKER_URL = 'memory://'
CELERY_RESULT_BACKEND = 'cache://'

# Channels - in-memory
CHANNEL_LAYERS = {
    'default': {
        'BACKEND': 'channels.layers.InMemoryChannelLayer',
    },
}

# Static files
STORAGES = {
    'default': {
        'BACKEND': 'django.core.files.storage.InMemoryStorage',
    },
    'staticfiles': {
        'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage',
    },
}

MEDIA_ROOT = '/tmp/test_media'

# Disable logging during tests
LOGGING = {
    'version': 1,
    'disable_existing_loggers': True,
    'handlers': {
        'null': {
            'class': 'logging.NullHandler',
        },
    },
    'root': {
        'handlers': ['null'],
    },
}

# Feature Flags - enable all for testing
FEATURES.update({
    'ENABLE_GANTT': True,
    'ENABLE_ROADMAP': True,
    'ENABLE_WIKI': True,
    'ENABLE_TIME_TRACKING': True,
    'ENABLE_BUDGET_TRACKING': True,
    'ENABLE_RISK_MANAGEMENT': True,
    'ENABLE_INTEGRATIONS': True,
    'ENABLE_WEBHOOKS': True,
    'ENABLE_GRAPHQL': True,
    'ENABLE_2FA': True,
    'ENABLE_SSO': True,
})

# Test-specific
TEST_RUNNER = 'pytest'