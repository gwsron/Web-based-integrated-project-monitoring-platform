"""
Signals for Projects app.
"""
from django.db.models.signals import post_save, pre_save, post_delete, m2m_changed
from django.dispatch import receiver
from django.utils import timezone
from django.contrib.contenttypes.models import ContentType

from projects.models import Project, Task, Comment, Attachment
from core.signals import (
    project_created, project_updated, task_created, task_updated,
    task_status_changed, task_assigned, task_moved
)
from accounts.models import AuditLog


@receiver(pre_save, sender=Project)
def project_pre_save(sender, instance, **kwargs):
    """Handle project pre-save."""
    if instance.pk:
        try:
            old = Project.objects.get(pk=instance.pk)
            instance._old_status = old.status
        except Project.DoesNotExist:
            pass


@receiver(post_save, sender=Project)
def project_post_save(sender, instance, created, **kwargs):
    """Handle project post-save."""
    if created:
        project_created.send(sender=sender, project=instance)
    else:
        project_updated.send(sender=sender, project=instance)

    # Log audit
    if hasattr(instance, '_old_status') and instance._old_status != instance.status:
        AuditLog.objects.create(
            user=instance.updated_by,
            organization=instance.organization,
            project=instance,
            action=AuditLog.Action.UPDATE,
            resource_type='Project',
            resource_id=instance.id,
            resource_repr=instance.name,
            changes={'status': {'old': instance._old_status, 'new': instance.status}},
        )


@receiver(pre_save, sender=Task)
def task_pre_save(sender, instance, **kwargs):
    """Handle task pre-save."""
    if instance.pk:
        try:
            old = Task.objects.get(pk=instance.pk)
            instance._old_status = old.status
            instance._old_assignee = old.assignee
            instance._old_sprint = old.sprint
        except Task.DoesNotExist:
            pass


@receiver(post_save, sender=Task)
def task_post_save(sender, instance, created, **kwargs):
    """Handle task post-save."""
    if created:
        task_created.send(sender=sender, task=instance)
    else:
        task_updated.send(sender=sender, task=instance)

    # Status change signal
    if hasattr(instance, '_old_status') and instance._old_status != instance.status:
        task_status_changed.send(
            sender=sender,
            task=instance,
            old_status=instance._old_status,
            new_status=instance.status,
        )

    # Assignee change signal
    if hasattr(instance, '_old_assignee') and instance._old_assignee != instance.assignee:
        task_assigned.send(
            sender=sender,
            task=instance,
            old_assignee=instance._old_assignee,
            new_assignee=instance.assignee,
        )

    # Sprint change signal
    if hasattr(instance, '_old_sprint') and instance._old_sprint != instance.sprint:
        task_moved.send(
            sender=sender,
            task=instance,
            from_sprint=instance._old_sprint,
            to_sprint=instance.sprint,
        )

    # Log audit for important changes
    changes = {}
    if hasattr(instance, '_old_status') and instance._old_status != instance.status:
        changes['status'] = {'old': instance._old_status, 'new': instance.status}
    if hasattr(instance, '_old_assignee') and instance._old_assignee != instance.assignee:
        changes['assignee'] = {
            'old': str(instance._old_assignee.id) if instance._old_assignee else None,
            'new': str(instance.assignee.id) if instance.assignee else None,
        }

    if changes:
        AuditLog.objects.create(
            user=instance.updated_by,
            organization=instance.project.organization,
            project=instance.project,
            action=AuditLog.Action.UPDATE,
            resource_type='Task',
            resource_id=instance.id,
            resource_repr=f'{instance.key}: {instance.title}',
            changes=changes,
        )


@receiver(post_save, sender=Comment)
def comment_post_save(sender, instance, created, **kwargs):
    """Handle comment creation."""
    if created:
        # Send notifications for mentions
        from accounts.models import User
        from notifications.models import Notification

        # Notify mentioned users
        for user in instance.mentions.all():
            if user != instance.created_by:
                Notification.objects.create(
                    recipient=user,
                    actor=instance.created_by,
                    verb='mentioned you in a comment',
                    target=instance,
                    project=instance.project,
                )

        # Notify watchers
        if instance.content_type.model == 'task':
            task = instance.content_object
            watchers = task.watchers.exclude(user=instance.created_by).select_related('user')
            for watch in watchers:
                Notification.objects.create(
                    recipient=watch.user,
                    actor=instance.created_by,
                    verb='commented on a task you are watching',
                    target=instance,
                    project=task.project,
                )


@receiver(post_save, sender=Attachment)
def attachment_post_save(sender, instance, created, **kwargs):
    """Handle attachment upload."""
    if created:
        AuditLog.objects.create(
            user=instance.created_by,
            organization=instance.project.organization if hasattr(instance, 'project') else None,
            project=instance.project if hasattr(instance, 'project') else None,
            action=AuditLog.Action.CREATE,
            resource_type='Attachment',
            resource_id=instance.id,
            resource_repr=instance.filename,
        )


@receiver(m2m_changed, sender=Task.labels.through)
def task_labels_changed(sender, instance, action, pk_set, **kwargs):
    """Handle task label changes."""
    if action in ['post_add', 'post_remove']:
        AuditLog.objects.create(
            user=instance.updated_by,
            organization=instance.project.organization,
            project=instance.project,
            action=AuditLog.Action.UPDATE,
            resource_type='Task',
            resource_id=instance.id,
            resource_repr=f'{instance.key}: {instance.title}',
            changes={'labels': {'added' if action == 'post_add' else 'removed': list(pk_set)}},
        )


@receiver(m2m_changed, sender=Task.blockers.through)
def task_blockers_changed(sender, instance, action, pk_set, **kwargs):
    """Handle task blocker changes."""
    if action in ['post_add', 'post_remove']:
        from projects.models import Task
        blockers = Task.objects.filter(id__in=pk_set)
        blocker_keys = [b.key for b in blockers]

        AuditLog.objects.create(
            user=instance.updated_by,
            organization=instance.project.organization,
            project=instance.project,
            action=AuditLog.Action.UPDATE,
            resource_type='Task',
            resource_id=instance.id,
            resource_repr=f'{instance.key}: {instance.title}',
            changes={'blockers': {'added' if action == 'post_add' else 'removed': blocker_keys}},
        )


# Import at bottom
from accounts.models import AuditLog