"""
Signals for Agile app.
"""
from django.db.models.signals import post_save, post_delete, m2m_changed
from django.dispatch import receiver
from django.utils import timezone

from agile.models import Sprint, Board, Column, Card, Epic
from projects.models import Task
from accounts.models import AuditLog
from core.signals import sprint_created, sprint_started, sprint_completed, board_updated, card_moved


@receiver(post_save, sender=Sprint)
def sprint_post_save(sender, instance, created, **kwargs):
    """Handle sprint creation/update."""
    if created:
        sprint_created.send(sender=sender, sprint=instance)
    else:
        # Check for status changes
        if hasattr(instance, '_old_status') and instance._old_status != instance.status:
            if instance.status == Sprint.Status.ACTIVE and instance._old_status == Sprint.Status.PLANNED:
                sprint_started.send(sender=sender, sprint=instance)
            elif instance.status == Sprint.Status.COMPLETED and instance._old_status == Sprint.Status.ACTIVE:
                sprint_completed.send(sender=sender, sprint=instance)


@receiver(post_save, sender=Board)
def board_post_save(sender, instance, created, **kwargs):
    """Handle board creation/update."""
    board_updated.send(sender=sender, board=instance, created=created)

    # Log audit
    AuditLog.objects.create(
        user=instance.updated_by,
        organization=instance.project.organization,
        project=instance.project,
        action=AuditLog.Action.CREATE if created else AuditLog.Action.UPDATE,
        resource_type='Board',
        resource_id=instance.id,
        resource_repr=f'{instance.project.key} - {instance.name}',
    )


@receiver(post_save, sender=Column)
def column_post_save(sender, instance, created, **kwargs):
    """Handle column creation/update."""
    board_updated.send(sender=sender, board=instance.board, column=instance, created=created)


@receiver(post_save, sender=Card)
def card_post_save(sender, instance, created, **kwargs):
    """Handle card creation/update."""
    if created:
        # Create card from task
        pass


@receiver(m2m_changed, sender=Card.task.through)
def card_task_changed(sender, instance, action, pk_set, **kwargs):
    """Handle card-task relationship changes."""
    pass


@receiver(post_save, sender=Epic)
def epic_post_save(sender, instance, created, **kwargs):
    """Handle epic creation/update."""
    if created:
        AuditLog.objects.create(
            user=instance.created_by,
            organization=instance.project.organization,
            project=instance.project,
            action=AuditLog.Action.CREATE,
            resource_type='Epic',
            resource_id=instance.id,
            resource_repr=f'{instance.project.key} - {instance.name}',
        )