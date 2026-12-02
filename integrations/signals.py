"""
Signals for Integrations app.
"""
from django.db.models.signals import post_save, post_delete
from django.dispatch import receiver
from django.utils import timezone

from integrations.models import Integration, IntegrationSyncLog, WebhookDelivery
from accounts.models import AuditLog
from core.signals import integration_synced, integration_failed, webhook_received, webhook_failed


@receiver(post_save, sender=Integration)
def integration_post_save(sender, instance, created, **kwargs):
    """Handle integration creation/update."""
    AuditLog.objects.create(
        user=instance.updated_by,
        organization=instance.organization,
        project=instance.project,
        action=AuditLog.Action.CREATE if created else AuditLog.Action.UPDATE,
        resource_type='Integration',
        resource_id=instance.id,
        resource_repr=f'{instance.name} ({instance.get_integration_type_display()})',
    )


@receiver(post_save, sender=IntegrationSyncLog)
def integration_sync_log_post_save(sender, instance, created, **kwargs):
    """Handle integration sync log creation."""
    if not created and instance.status in [IntegrationSyncLog.Status.COMPLETED, IntegrationSyncLog.Status.FAILED]:
        integration = instance.integration
        integration.last_synced_at = instance.completed_at
        integration.last_sync_status = instance.status

        if instance.status == IntegrationSyncLog.Status.FAILED:
            integration_failed.send(sender=sender, integration=integration, error=instance.errors)
            integration.last_sync_error = str(instance.errors)
        else:
            integration_synced.send(sender=sender, integration=integration, stats={
                'items_processed': instance.items_processed,
                'items_created': instance.items_created,
                'items_updated': instance.items_updated,
                'items_deleted': instance.items_deleted,
            })
            integration.last_sync_error = ''

        integration.save(update_fields=['last_synced_at', 'last_sync_status', 'last_sync_error', 'modified'])


@receiver(post_save, sender=WebhookDelivery)
def webhook_delivery_post_save(sender, instance, created, **kwargs):
    """Handle webhook delivery."""
    if not created and instance.status == WebhookDelivery.Status.FAILED:
        webhook_failed.send(sender=sender, endpoint=instance.endpoint, error=instance.error)


@receiver(post_save, sender='integrations.GitCommit')
def git_commit_post_save(sender, instance, created, **kwargs):
    """Handle git commit creation."""
    if created:
        # Link to tasks mentioned in commit message
        import re
        from projects.models import Task

        # Pattern: PROJ-123, #123, etc.
        task_keys = re.findall(r'([A-Z]+-\d+)', instance.message)
        for key in task_keys:
            try:
                task = Task.objects.get(key=key, project=instance.project, is_active=True)
                instance.tasks.add(task)
            except Task.DoesNotExist:
                pass


@receiver(post_save, sender='integrations.GitPullRequest')
def git_pull_request_post_save(sender, instance, created, **kwargs):
    """Handle git pull request creation."""
    if created:
        # Link to tasks mentioned in title/body
        import re
        from projects.models import Task

        text = f'{instance.title} {instance.body}'
        task_keys = re.findall(r'([A-Z]+-\d+)', text)
        for key in task_keys:
            try:
                task = Task.objects.get(key=key, project=instance.project, is_active=True)
                instance.tasks.add(task)
            except Task.DoesNotExist:
                pass