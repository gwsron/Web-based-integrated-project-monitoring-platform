"""
Signals for Dashboards app.
"""
from django.db.models.signals import post_save, post_delete
from django.dispatch import receiver
from django.utils import timezone

from dashboards.models import Dashboard, Widget, Report, ReportExecution
from accounts.models import AuditLog


@receiver(post_save, sender=Dashboard)
def dashboard_post_save(sender, instance, created, **kwargs):
    """Handle dashboard creation/update."""
    if created:
        AuditLog.objects.create(
            user=instance.owner,
            organization=instance.project.organization if instance.project else instance.owner.organizations.first(),
            project=instance.project,
            action=AuditLog.Action.CREATE,
            resource_type='Dashboard',
            resource_id=instance.id,
            resource_repr=instance.name,
        )


@receiver(post_save, sender=Widget)
def widget_post_save(sender, instance, created, **kwargs):
    """Handle widget creation/update."""
    pass


@receiver(post_save, sender=Report)
def report_post_save(sender, instance, created, **kwargs):
    """Handle report creation/update."""
    if created:
        AuditLog.objects.create(
            user=instance.owner,
            organization=instance.organization,
            project=instance.project,
            action=AuditLog.Action.CREATE,
            resource_type='Report',
            resource_id=instance.id,
            resource_repr=instance.name,
        )


@receiver(post_save, sender=ReportExecution)
def report_execution_post_save(sender, instance, created, **kwargs):
    """Handle report execution."""
    if not created and instance.status in [ReportExecution.Status.COMPLETED, ReportExecution.Status.FAILED]:
        # Update report's last_generated and next_generation
        report = instance.report
        if instance.status == ReportExecution.Status.COMPLETED:
            report.last_generated = instance.completed_at

        if report.is_scheduled and report.schedule_cron:
            from croniter import croniter
            base = timezone.now()
            cron = croniter(report.schedule_cron, base)
            report.next_generation = cron.get_next(timezone.datetime)

        report.save(update_fields=['last_generated', 'next_generation', 'modified'])