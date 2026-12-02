"""
Celery configuration for Project Monitor.
"""
import os
from celery import Celery
from celery.schedules import crontab

# Set the default Django settings module
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'core.settings')

app = Celery('project_monitor')

# Using a string here means the worker doesn't have to serialize
# the configuration object to child processes.
app.config_from_object('django.conf:settings', namespace='CELERY')

# Load task modules from all registered Django apps.
app.autodiscover_tasks()

# Celery Beat Schedule
app.conf.beat_schedule = {
    # Daily project snapshots for analytics
    'create-daily-snapshots': {
        'task': 'analytics.tasks.create_daily_snapshots',
        'schedule': crontab(hour=0, minute=30),  # Run at 00:30 daily
    },
    
    # Weekly report generation
    'generate-weekly-reports': {
        'task': 'analytics.tasks.generate_scheduled_reports',
        'schedule': crontab(hour=6, minute=0, day_of_week=1),  # Monday 6 AM
    },
    
    # Cleanup old analytics events (keep 90 days)
    'cleanup-analytics-events': {
        'task': 'analytics.tasks.cleanup_old_events',
        'schedule': crontab(hour=2, minute=0, day_of_week=0),  # Sunday 2 AM
    },
    
    # Send deadline reminders
    'send-deadline-reminders': {
        'task': 'tasks.tasks.send_deadline_reminders',
        'schedule': crontab(hour=9, minute=0),  # Daily at 9 AM
    },
    
    # Send weekly digest emails
    'send-weekly-digest': {
        'task': 'teams.tasks.send_weekly_digest',
        'schedule': crontab(hour=8, minute=0, day_of_week=1),  # Monday 8 AM
    },
    
    # Update project health scores
    'update-project-health': {
        'task': 'analytics.tasks.update_project_health_scores',
        'schedule': crontab(minute='*/15'),  # Every 15 minutes
    },
}

app.conf.timezone = 'UTC'

@app.task(bind=True, ignore_result=True)
def debug_task(self):
    print(f'Request: {self.request!r}')