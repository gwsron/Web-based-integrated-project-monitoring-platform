"""
Signals for Project Monitoring Platform.
"""
from django.db.models.signals import post_save, pre_save, post_delete, m2m_changed
from django.dispatch import receiver
from django.contrib.auth import get_user_model
from django.core.cache import cache

User = get_user_model()


@receiver(post_save, sender=User)
def user_post_save(sender, instance, created, **kwargs):
    """Handle user creation."""
    if created:
        # Create default profile if needed
        from accounts.models import UserProfile
        UserProfile.objects.get_or_create(user=instance)

        # Send welcome notification
        from notifications.models import Notification
        Notification.objects.create(
            recipient=instance,
            verb='Welcome to Project Monitor!',
            description='Get started by creating your first project or joining an organization.',
            level='success',
        )


@receiver(pre_save, sender=User)
def user_pre_save(sender, instance, **kwargs):
    """Normalize user data before save."""
    if instance.email:
        instance.email = instance.email.lower().strip()


def invalidate_organization_cache(organization_id):
    """Invalidate cache for organization."""
    cache.delete(f'pm:org:{organization_id}:members')
    cache.delete(f'pm:org:{organization_id}:projects')
    cache.delete(f'pm:org:{organization_id}:stats')


def invalidate_project_cache(project_id):
    """Invalidate cache for project."""
    cache.delete(f'pm:project:{project_id}:members')
    cache.delete(f'pm:project:{project_id}:tasks')
    cache.delete(f'pm:project:{project_id}:sprints')
    cache.delete(f'pm:project:{project_id}:stats')


# Signal receivers for cache invalidation
@receiver(post_save, sender='accounts.Organization')
@receiver(post_delete, sender='accounts.Organization')
def organization_changed(sender, instance, **kwargs):
    invalidate_organization_cache(instance.id)


@receiver(post_save, sender='accounts.Membership')
@receiver(post_delete, sender='accounts.Membership')
def membership_changed(sender, instance, **kwargs):
    invalidate_organization_cache(instance.organization_id)


@receiver(post_save, sender='projects.Project')
@receiver(post_delete, sender='projects.Project')
def project_changed(sender, instance, **kwargs):
    invalidate_organization_cache(instance.organization_id)
    invalidate_project_cache(instance.id)


@receiver(post_save, sender='projects.Task')
@receiver(post_delete, sender='projects.Task')
def task_changed(sender, instance, **kwargs):
    invalidate_project_cache(instance.project_id)
    # Invalidate sprint cache if task belongs to sprint
    if instance.sprint_id:
        cache.delete(f'pm:sprint:{instance.sprint_id}:tasks')


@receiver(post_save, sender='agile.Sprint')
@receiver(post_delete, sender='agile.Sprint')
def sprint_changed(sender, instance, **kwargs):
    invalidate_project_cache(instance.project_id)


@receiver(m2m_changed, sender='projects.Project.members.through')
def project_members_changed(sender, instance, action, **kwargs):
    if action in ['post_add', 'post_remove', 'post_clear']:
        invalidate_project_cache(instance.id)


# Custom signals
from django.dispatch import Signal

# Organization signals
organization_created = Signal()
organization_updated = Signal()
organization_deleted = Signal()

# Project signals
project_created = Signal()
project_updated = Signal()
project_deleted = Signal()
project_archived = Signal()

# Task signals
task_created = Signal()
task_updated = Signal()
task_deleted = Signal()
task_status_changed = Signal()
task_assigned = Signal()
task_moved = Signal()

# Sprint signals
sprint_created = Signal()
sprint_started = Signal()
sprint_completed = Signal()
sprint_closed = Signal()

# Board signals
board_updated = Signal()
card_moved = Signal()

# Resource signals
allocation_created = Signal()
allocation_updated = Signal()
timesheet_submitted = Signal()
timesheet_approved = Signal()

# Finance signals
budget_created = Signal()
expense_submitted = Signal()
expense_approved = Signal()
invoice_generated = Signal()

# Document signals
document_uploaded = Signal()
document_approved = Signal()
document_version_created = Signal()

# Risk signals
risk_created = Signal()
risk_mitigated = Signal()
issue_escalated = Signal()

# Integration signals
integration_synced = Signal()
integration_failed = Signal()
webhook_received = Signal()
webhook_failed = Signal()