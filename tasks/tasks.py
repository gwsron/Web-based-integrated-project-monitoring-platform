"""
Celery tasks for Tasks app.
"""
from celery import shared_task
from django.utils import timezone
from django.db.models import Sum

@shared_task
def send_deadline_reminders():
    """Send deadline reminders for upcoming tasks."""
    from tasks.models import Task
    from teams.models import Notification
    from django.utils import timezone
    from datetime import timedelta
    
    # Tasks due in 1 day
    tomorrow = timezone.now().date() + timedelta(days=1)
    tasks_due_soon = Task.objects.filter(
        due_date=tomorrow,
        status__in=['backlog', 'todo', 'in_progress', 'in_review']
    ).select_related('assignee', 'project', 'created_by')
    
    sent = 0
    for task in tasks_due_soon:
        if task.assignee:
            Notification.objects.create(
                recipient=task.assignee,
                sender=task.created_by,
                notification_type='deadline_approaching',
                title=f'Task due tomorrow: {task.title}',
                message=f'Task "{task.title}" ({task.task_key}) is due tomorrow.',
                related_project=task.project,
                related_task=task,
                action_url=task.get_absolute_url(),
                action_text='View Task',
            )
            sent += 1
    
    # Tasks due in 3 days
    in_three_days = timezone.now().date() + timedelta(days=3)
    tasks_due_later = Task.objects.filter(
        due_date=in_three_days,
        status__in=['backlog', 'todo', 'in_progress', 'in_review']
    ).select_related('assignee', 'project', 'created_by')
    
    for task in tasks_due_later:
        if task.assignee:
            Notification.objects.create(
                recipient=task.assignee,
                sender=task.created_by,
                notification_type='deadline_approaching',
                title=f'Task due in 3 days: {task.title}',
                message=f'Task "{task.title}" ({task.task_key}) is due in 3 days.',
                related_project=task.project,
                related_task=task,
                action_url=task.get_absolute_url(),
                action_text='View Task',
            )
            sent += 1
    
    # Overdue tasks reminder (daily)
    overdue_tasks = Task.objects.filter(
        due_date__lt=timezone.now().date(),
        status__in=['backlog', 'todo', 'in_progress', 'in_review']
    ).select_related('assignee', 'project', 'created_by')
    
    for task in overdue_tasks:
        if task.assignee:
            # Only send if no overdue notification sent in last 24 hours
            recent = Notification.objects.filter(
                recipient=task.assignee,
                related_task=task,
                notification_type='deadline_approaching',
                created_at__gte=timezone.now() - timedelta(hours=24)
            ).exists()
            
            if not recent:
                Notification.objects.create(
                    recipient=task.assignee,
                    sender=task.created_by,
                    notification_type='deadline_approaching',
                    title=f'Overdue task: {task.title}',
                    message=f'Task "{task.title}" ({task.task_key}) is overdue.',
                    related_project=task.project,
                    related_task=task,
                    action_url=task.get_absolute_url(),
                    action_text='View Task',
                )
                sent += 1
    
    return f"Sent {sent} deadline reminders"


@shared_task
def update_task_progress(task_id):
    """Update task progress based on subtasks."""
    from tasks.models import Task
    
    try:
        task = Task.objects.get(id=task_id)
    except Task.DoesNotExist:
        return "Task not found"
    
    subtasks = task.subtasks.all()
    if subtasks.exists():
        total = subtasks.count()
        completed = subtasks.filter(status='done').count()
        task.progress = round((completed / total) * 100) if total > 0 else 0
        task.save(update_fields=['progress', 'updated_at'])
    
    return f"Updated progress for {task.task_key}: {task.progress}%"


@shared_task
def recalculate_project_stats(project_id):
    """Recalculate project statistics."""
    from projects.models import Project
    from tasks.models import Task
    from django.db.models import Sum
    
    try:
        project = Project.objects.get(id=project_id)
    except Project.DoesNotExist:
        return "Project not found"
    
    tasks = project.tasks.all()
    project.task_count = tasks.count()
    project.completed_count = tasks.filter(status='done').count()
    
    # Update time tracking
    total_estimated = tasks.aggregate(total=Sum('estimated_hours'))['total']
    total_logged = tasks.aggregate(total=Sum('logged_hours'))['total']
    
    if total_estimated:
        project.total_estimated_hours = total_estimated
    if total_logged:
        project.total_logged_hours = total_logged
    
    project.save(update_fields=[
        'task_count', 'completed_count', 
        'total_estimated_hours', 'total_logged_hours',
        'updated_at'
    ])
    
    return f"Recalculated stats for {project.name}"


@shared_task
def cleanup_old_tasks():
    """Archive old cancelled tasks."""
    from tasks.models import Task
    from django.utils import timezone
    from datetime import timedelta
    
    cutoff = timezone.now() - timedelta(days=365)
    old_cancelled = Task.objects.filter(
        status='cancelled',
        updated_at__lt=cutoff
    )
    
    count = old_cancelled.count()
    # Could archive to separate model instead of deleting
    # For now, just mark as archived
    old_cancelled.update(
        status='archived',
        description='[ARCHIVED] ' + Task.objects.filter(
            status='cancelled', updated_at__lt=cutoff
        ).values_list('description', flat=True)
    )
    
    return f"Archived {count} old cancelled tasks"