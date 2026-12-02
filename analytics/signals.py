"""
Signals for Analytics app.
"""
from django.db.models.signals import post_save
from django.dispatch import receiver
from django.utils import timezone
from analytics.models import ProjectSnapshot, AnalyticsEvent
from projects.models import Project
from tasks.models import Task


@receiver(post_save, sender=Project)
def create_project_snapshot(sender, instance, **kwargs):
    """Create daily project snapshot for analytics."""
    # Only create snapshot once per day
    today = timezone.now().date()
    snapshot, created = ProjectSnapshot.objects.get_or_create(
        project=instance,
        date=today,
        defaults={
            'total_tasks': instance.tasks.count(),
            'completed_tasks': instance.tasks.filter(status='done').count(),
            'in_progress_tasks': instance.tasks.filter(status='in_progress').count(),
            'overdue_tasks': instance.tasks.filter(
                status__in=['backlog', 'todo', 'in_progress', 'in_review'],
                due_date__lt=today
            ).count(),
            'total_estimated_hours': instance.tasks.aggregate(
                total=Sum('estimated_hours')
            )['total'] or 0,
            'total_logged_hours': instance.tasks.aggregate(
                total=Sum('logged_hours')
            )['total'] or 0,
            'active_members': instance.members.filter(is_active=True).count(),
            'progress_percentage': instance.progress_percentage,
        }
    )
    
    if not created:
        # Update existing snapshot
        snapshot.total_tasks = instance.tasks.count()
        snapshot.completed_tasks = instance.tasks.filter(status='done').count()
        snapshot.in_progress_tasks = instance.tasks.filter(status='in_progress').count()
        snapshot.overdue_tasks = instance.tasks.filter(
            status__in=['backlog', 'todo', 'in_progress', 'in_review'],
            due_date__lt=today
        ).count()
        snapshot.total_estimated_hours = instance.tasks.aggregate(
            total=Sum('estimated_hours')
        )['total'] or 0
        snapshot.total_logged_hours = instance.tasks.aggregate(
            total=Sum('logged_hours')
        )['total'] or 0
        snapshot.active_members = instance.members.filter(is_active=True).count()
        snapshot.progress_percentage = instance.progress_percentage
        snapshot.save()


@receiver(post_save, sender=Task)
def track_task_analytics(sender, instance, created, **kwargs):
    """Track task analytics events."""
    if created:
        AnalyticsEvent.objects.create(
            user=instance.created_by,
            event_type='task_create',
            event_name='Task Created',
            project=instance.project,
            task=instance,
            properties={
                'task_type': instance.task_type,
                'priority': instance.priority,
                'status': instance.status,
            }
        )
    else:
        # Track status changes
        try:
            old = Task.objects.get(pk=instance.pk)
            if old.status != instance.status:
                AnalyticsEvent.objects.create(
                    user=instance.assignee or instance.created_by,
                    event_type='task_update',
                    event_name='Task Status Changed',
                    project=instance.project,
                    task=instance,
                    properties={
                        'old_status': old.status,
                        'new_status': instance.status,
                    }
                )
                
                if instance.status == 'done':
                    AnalyticsEvent.objects.create(
                        user=instance.assignee or instance.created_by,
                        event_type='task_complete',
                        event_name='Task Completed',
                        project=instance.project,
                        task=instance,
                        properties={
                            'priority': instance.priority,
                            'time_to_complete': (timezone.now() - instance.created_at).total_seconds() / 3600,
                        }
                    )
        except Task.DoesNotExist:
            pass


from django.db.models import Sum