"""
Signals for Resources app.
"""
from django.db.models.signals import post_save, post_delete, m2m_changed
from django.dispatch import receiver
from django.utils import timezone

from resources.models import Resource, Allocation, Timesheet, TimesheetEntry, WorkLog
from accounts.models import AuditLog
from core.signals import allocation_created, allocation_updated, timesheet_submitted, timesheet_approved


@receiver(post_save, sender=Resource)
def resource_post_save(sender, instance, created, **kwargs):
    """Handle resource creation."""
    if created:
        AuditLog.objects.create(
            user=instance.created_by,
            organization=instance.organization,
            action=AuditLog.Action.CREATE,
            resource_type='Resource',
            resource_id=instance.id,
            resource_repr=instance.name,
        )


@receiver(post_save, sender=Allocation)
def allocation_post_save(sender, instance, created, **kwargs):
    """Handle allocation creation/update."""
    if created:
        allocation_created.send(sender=sender, allocation=instance)
    else:
        allocation_updated.send(sender=sender, allocation=instance)

    AuditLog.objects.create(
        user=instance.updated_by,
        organization=instance.project.organization,
        project=instance.project,
        action=AuditLog.Action.CREATE if created else AuditLog.Action.UPDATE,
        resource_type='Allocation',
        resource_id=instance.id,
        resource_repr=f'{instance.resource.name} -> {instance.project.key}',
    )


@receiver(post_save, sender=Timesheet)
def timesheet_post_save(sender, instance, created, **kwargs):
    """Handle timesheet creation/update."""
    if not created and instance.status == Timesheet.Status.SUBMITTED:
        timesheet_submitted.send(sender=sender, timesheet=instance)
    elif not created and instance.status == Timesheet.Status.APPROVED:
        timesheet_approved.send(sender=sender, timesheet=instance)


@receiver(post_save, sender=TimesheetEntry)
def timesheet_entry_post_save(sender, instance, created, **kwargs):
    """Handle timesheet entry creation/update."""
    # Recalculate timesheet totals
    instance.timesheet.calculate_totals()


@receiver(post_delete, sender=TimesheetEntry)
def timesheet_entry_post_delete(sender, instance, **kwargs):
    """Handle timesheet entry deletion."""
    instance.timesheet.calculate_totals()


@receiver(post_save, sender=WorkLog)
def worklog_post_save(sender, instance, created, **kwargs):
    """Handle work log creation."""
    if created:
        AuditLog.objects.create(
            user=instance.user,
            organization=instance.project.organization,
            project=instance.project,
            action=AuditLog.Action.CREATE,
            resource_type='WorkLog',
            resource_id=instance.id,
            resource_repr=f'{instance.user} - {instance.task.key} - {instance.hours}h',
        )