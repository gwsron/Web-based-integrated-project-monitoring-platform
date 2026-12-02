"""
Celery tasks for Teams app.
"""
from celery import shared_task
from django.utils import timezone
from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.conf import settings

@shared_task
def send_weekly_digest():
    """Send weekly digest emails to users."""
    from teams.models import User, NotificationPreference
    from projects.models import Project
    from tasks.models import Task
    from django.db.models import Count
    
    users = User.objects.filter(
        is_active=True,
        weekly_digest=True,
        notification_preferences__email_weekly_digest=True
    ).prefetch_related(
        'notification_preferences',
        'project_memberships__project',
        'assigned_tasks'
    )
    
    sent = 0
    for user in users:
        # Get user's projects
        projects = Project.objects.filter(
            members__user=user,
            members__is_active=True,
            is_active=True
        )
        
        # Get assigned tasks
        my_tasks = Task.objects.filter(
            assignee=user,
            status__in=['backlog', 'todo', 'in_progress', 'in_review']
        ).select_related('project')
        
        # Get completed tasks this week
        week_ago = timezone.now() - timezone.timedelta(days=7)
        completed_this_week = Task.objects.filter(
            assignee=user,
            status='done',
            completed_at__gte=week_ago
        ).count()
        
        # Get overdue tasks
        overdue = my_tasks.filter(due_date__lt=timezone.now().date()).count()
        
        context = {
            'user': user,
            'projects_count': projects.count(),
            'active_tasks_count': my_tasks.count(),
            'completed_this_week': completed_this_week,
            'overdue_count': overdue,
            'projects': projects[:5],
            'my_tasks': my_tasks[:10],
            'week_ago': week_ago,
        }
        
        html_message = render_to_string('teams/emails/weekly_digest.html', context)
        plain_message = render_to_string('teams/emails/weekly_digest.txt', context)
        
        send_mail(
            subject=f'Weekly Digest - {timezone.now().strftime("%B %d, %Y")}',
            message=plain_message,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[user.email],
            html_message=html_message,
            fail_silently=True,
        )
        sent += 1
    
    return f"Sent {sent} weekly digests"


@shared_task
def send_notification_email(notification_id):
    """Send email notification."""
    from teams.models import Notification, NotificationPreference
    from django.core.mail import send_mail
    from django.template.loader import render_to_string
    from django.conf import settings
    
    try:
        notification = Notification.objects.select_related('recipient', 'sender').get(id=notification_id)
    except Notification.DoesNotExist:
        return "Notification not found"
    
    user = notification.recipient
    prefs, _ = NotificationPreference.objects.get_or_create(user=user)
    
    # Check email preferences
    email_field_map = {
        'task_assigned': 'email_task_assigned',
        'task_updated': 'email_task_updated',
        'task_comment': 'email_task_comment',
        'project_invite': 'email_project_invite',
        'team_invite': 'email_team_invite',
        'mention': 'email_mentions',
    }
    
    email_field = email_field_map.get(notification.notification_type)
    if email_field and not getattr(prefs, email_field, True):
        return "Email disabled for this notification type"
    
    context = {
        'notification': notification,
        'user': user,
    }
    
    html_message = render_to_string('teams/emails/notification.html', context)
    plain_message = render_to_string('teams/emails/notification.txt', context)
    
    send_mail(
        subject=notification.title,
        message=plain_message,
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[user.email],
        html_message=html_message,
        fail_silently=True,
    )
    
    return "Email sent"


@shared_task
def cleanup_inactive_users():
    """Cleanup inactive users (soft delete after 1 year)."""
    from teams.models import User
    from django.utils import timezone
    from datetime import timedelta
    
    cutoff = timezone.now() - timedelta(days=365)
    inactive_users = User.objects.filter(
        is_active=True,
        last_login__lt=cutoff,
        is_superuser=False
    )
    
    count = 0
    for user in inactive_users:
        user.is_active = False
        user.save(update_fields=['is_active'])
        count += 1
    
    return f"Deactivated {count} inactive users"