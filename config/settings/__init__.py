"""
Settings package for Project Monitoring Platform.
"""
import os

# Determine which settings to use
ENV = os.environ.get('DJANGO_SETTINGS_MODULE', 'config.settings.development')

if ENV == 'config.settings.production':
    from .production import *
elif ENV == 'config.settings.testing':
    from .testing import *
else:
    from .development import *