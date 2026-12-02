"""
Signals for Risks app.
"""
from django.db.models.signals import post_save, post_delete
from django.dispatch import receiver
from django.utils import timezone

from risks.models import Risk, RiskMitigation, Issue, RAIDLog
from accounts.models import AuditLog
from core.signals import risk_created, risk_mitigated, issue_escalated


@receiver(post_save, sender=Risk)
def risk_post_save(sender, instance, created, **kwargs):
    """Handle risk creation/update."""
    if created:
        risk_created.send(sender=sender, risk=instance)

    AuditLog.objects.create(
        user=instance.updated_by,
        organization=instance.project.organization,
        project=instance.project,
        action=AuditLog.Action.CREATE if created else AuditLog.Action.UPDATE,
        resource_type='Risk',
        resource_id=instance.id,
        resource_repr=f'{instance.project.key} - {instance.title}',
    )


@receiver(post_save, sender=RiskMitigation)
def risk_mitigation_post_save(sender, instance, created, **kwargs):
    """Handle risk mitigation creation/update."""
    if created:
        risk_mitigated.send(sender=sender, mitigation=instance)


@receiver(post_save, sender=Issue)
def issue_post_save(sender, instance, created, **kwargs):
    """Handle issue creation/update."""
    if instance.escalated and not getattr(instance, '_escalated_before', False):
        issue_escalated.send(sender=sender, issue=instance)

    AuditLog.objects.create(
        user=instance.updated_by,
        organization=instance.project.organization,
        project=instance.project,
        action=AuditLog.Action.CREATE if created else AuditLog.Action.UPDATE,
        resource_type='Issue',
        resource_id=instance.id,
        resource_repr=f'{instance.project.key} - {instance.title}',
    )


@receiver(pre_save, sender=Issue)
def issue_pre_save(sender, instance, **kwargs):
    """Handle issue pre-save."""
    if instance.pk:
        try:
            old = Issue.objects.get(pk=instance.pk)
            instance._escalated_before = old.escalated
        except Issue.DoesNotExist:
            pass


@receiver(post_save, sender=RAIDLog)
def raid_log_post_save(sender, instance, created, **kwargs):
    """Handle RAID log entry creation/update."""
    AuditLog.objects.create(
        user=instance.updated_by,
        organization=instance.project.organization,
        project=instance.project,
        action=AuditLog.Action.CREATE if created else AuditLog.Action.UPDATE,
        resource_type='RAIDLog',
        resource_id=instance.id,
        resource_repr=f'{instance.project.key} - {instance.get_entry_type_display()}: {instance.title}',
    )