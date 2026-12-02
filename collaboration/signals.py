"""
Signals for Collaboration app.
"""
from django.db.models.signals import post_save, post_delete
from django.dispatch import receiver
from django.utils import timezone

from collaboration.models import Comment, Notification, Activity, Announcement
from accounts.models import AuditLog
from core.signals import task_comment_added


@receiver(post_save, sender=Comment)
def comment_post_save(sender, instance, created, **kwargs):
    """Handle comment creation."""
    if created:
        # Create activity
        Activity.objects.create(
            actor=instance.created_by,
            verb='commented',
            target_content_type=instance.content_type,
            target_object_id=instance.object_id,
            project=instance.project,
            data={
                'comment_id': str(instance.id),
                'content_preview': instance.content[:200],
            },
        )

        # Send signal for task comments
        if instance.content_type.model == 'task':
            from projects.models import Task
            try:
                task = Task.objects.get(id=instance.object_id)
                task_comment_added.send(sender=sender, task=task, comment=instance)
            except Task.DoesNotExist:
                pass


@receiver(post_save, sender=Notification)
def notification_post_save(sender, instance, created, **kwargs):
    """Handle notification creation."""
    if created:
        # Send email if user prefers
        if instance.recipient.notification_preferences:
            prefs = instance.recipient.notification_preferences
            should_email = False

            if instance.type == Notification.Type.MENTIONED and prefs.email_on_mention:
                should_email = True
            elif instance.type == Notification.Type.ASSIGNED and prefs.email_on_assign:
                should_email = True
            elif instance.type == Notification.Type.COMMENTED and prefs.email_on_comment:
                should_email = True
            elif instance.type == Notification.Type.STATUS_CHANGED and prefs.email_on_status_change:
                should_email = True

            if should_email:
                # TODO: Send email asynchronously
                instance.email_sent = True
                instance.email_sent_at = timezone.now()
                instance.save(update_fields=['email_sent', 'email_sent_at'])


@receiver(post_save, sender=Announcement)
def announcement_post_save(sender, instance, created, **kwargs):
    """Handle announcement creation."""
    if created and instance.is_published:
        instance.published_at = timezone.now()
        instance.save(update_fields=['published_at'])