"""
Celery tasks for Analytics app.
"""
from celery import shared_task
from django.utils import timezone
from django.db.models import Sum, Count, Avg
from datetime import timedelta

@shared_task
def create_daily_snapshots():
    """Create daily project snapshots for analytics."""
    from analytics.models import ProjectSnapshot
    from projects.models import Project
    from tasks.models import Task
    
    today = timezone.now().date()
    projects = Project.objects.filter(is_active=True)
    
    for project in projects:
        tasks = project.tasks.all()
        
        snapshot, created = ProjectSnapshot.objects.get_or_create(
            project=project,
            date=today,
            defaults={
                'total_tasks': tasks.count(),
                'completed_tasks': tasks.filter(status='done').count(),
                'in_progress_tasks': tasks.filter(status='in_progress').count(),
                'overdue_tasks': tasks.filter(
                    status__in=['backlog', 'todo', 'in_progress', 'in_review'],
                    due_date__lt=today
                ).count(),
                'total_estimated_hours': tasks.aggregate(total=Sum('estimated_hours'))['total'] or 0,
                'total_logged_hours': tasks.aggregate(total=Sum('logged_hours'))['total'] or 0,
                'active_members': project.members.filter(is_active=True).count(),
                'progress_percentage': project.progress_percentage,
            }
        )
        
        if not created:
            snapshot.total_tasks = tasks.count()
            snapshot.completed_tasks = tasks.filter(status='done').count()
            snapshot.in_progress_tasks = tasks.filter(status='in_progress').count()
            snapshot.overdue_tasks = tasks.filter(
                status__in=['backlog', 'todo', 'in_progress', 'in_review'],
                due_date__lt=today
            ).count()
            snapshot.total_estimated_hours = tasks.aggregate(total=Sum('estimated_hours'))['total'] or 0
            snapshot.total_logged_hours = tasks.aggregate(total=Sum('logged_hours'))['total'] or 0
            snapshot.active_members = project.members.filter(is_active=True).count()
            snapshot.progress_percentage = project.progress_percentage
            snapshot.save()
    
    return f"Created/updated snapshots for {projects.count()} projects"


@shared_task
def generate_scheduled_reports():
    """Generate scheduled reports."""
    from analytics.models import Report
    from django.core.mail import EmailMessage
    from django.template.loader import render_to_string
    
    reports = Report.objects.filter(
        is_scheduled=True,
        schedule_frequency='weekly',
        next_generation__lte=timezone.now()
    )
    
    generated = 0
    for report in reports:
        # Generate report data
        from analytics.views import generate_report_data
        data = generate_report_data(report)
        
        # Render HTML
        html_content = render_to_string('analytics/report_email.html', {
            'report': report,
            'data': data,
        })
        
        # Send to recipients
        for recipient in report.schedule_recipients.all():
            email = EmailMessage(
                subject=f'Weekly Report: {report.name}',
                body=html_content,
                from_email=None,
                to=[recipient.email],
            )
            email.content_subtype = 'html'
            email.send()
        
        report.last_generated = timezone.now()
        report.next_generation = timezone.now() + timedelta(weeks=1)
        report.save()
        generated += 1
    
    return f"Generated {generated} scheduled reports"


@shared_task
def cleanup_old_events():
    """Cleanup old analytics events."""
    from analytics.models import AnalyticsEvent
    
    cutoff = timezone.now() - timedelta(days=90)
    deleted, _ = AnalyticsEvent.objects.filter(created_at__lt=cutoff).delete()
    
    return f"Deleted {deleted} old analytics events"


@shared_task
def update_project_health_scores():
    """Update project health scores for dashboard."""
    from projects.models import Project
    from tasks.models import Task
    
    projects = Project.objects.filter(is_active=True)
    updated = 0
    
    for project in projects:
        tasks = project.tasks.all()
        total = tasks.count()
        completed = tasks.filter(status='done').count()
        overdue = tasks.filter(
            status__in=['backlog', 'todo', 'in_progress', 'in_review'],
            due_date__lt=timezone.now().date()
        ).count()
        
        progress = (completed / total * 100) if total > 0 else 0
        overdue_rate = (overdue / total * 100) if total > 0 else 0
        
        health_score = 100 - overdue_rate * 2 - (100 - progress) * 0.5
        health_score = max(0, min(100, health_score))
        
        # Store in cache or model
        from django.core.cache import cache
        cache.set(f'project_health_{project.id}', {
            'score': round(health_score, 1),
            'progress': round(progress, 1),
            'overdue': overdue,
            'total': total,
            'completed': completed,
        }, 900)  # 15 minutes
        
        updated += 1
    
    return f"Updated health scores for {updated} projects"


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
    ).select_related('assignee', 'project')
    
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
    ).select_related('assignee', 'project')
    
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
    
    return f"Sent {sent} deadline reminders"