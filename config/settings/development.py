"""
Development settings for Project Monitoring Platform.
"""
from .base import *

# Debug
DEBUG = True

# Security
ALLOWED_HOSTS = ['localhost', '127.0.0.1', '0.0.0.0', '[::1]']
CORS_ALLOW_ALL_ORIGINS = True

# Email
EMAIL_BACKEND = 'django.core.mail.backends.console.EmailBackend'

# Django Debug Toolbar
INSTALLED_APPS += ['debug_toolbar']
MIDDLEWARE.insert(0, 'debug_toolbar.middleware.DebugToolbarMiddleware')
INTERNAL_IPS = ['127.0.0.1', '10.0.2.2']

DEBUG_TOOLBAR_CONFIG = {
    'SHOW_TOOLBAR_CALLBACK': lambda request: True,
    'SHOW_TEMPLATE_CONTEXT': True,
    'ENABLE_STACKTRACES': True,
}

# Disable caching in development
CACHES = {
    'default': {
        'BACKEND': 'django.core.cache.backends.dummy.DummyCache',
    },
    'sessions': {
        'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
    },
}

# Celery - run tasks eagerly in development
CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True

# Logging - more verbose in development
LOGGING['loggers']['django.db.backends']['level'] = 'DEBUG'
LOGGING['loggers']['core']['level'] = 'DEBUG'

# Django Extensions
INSTALLED_APPS += ['django_extensions']

# Sentry (disabled in development)
SENTRY_DSN = os.environ.get('SENTRY_DSN', '')

# Feature Flags - enable all for development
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