"""
Signals for Documents app.
"""
from django.db.models.signals import post_save, post_delete
from django.dispatch import receiver
from django.utils import timezone

from documents.models import Document, DocumentVersion, WikiPage, WikiPageVersion, DocumentComment
from accounts.models import AuditLog
from core.signals import document_uploaded, document_approved


@receiver(post_save, sender=Document)
def document_post_save(sender, instance, created, **kwargs):
    """Handle document creation/update."""
    if created:
        document_uploaded.send(sender=sender, document=instance)

    AuditLog.objects.create(
        user=instance.updated_by,
        organization=instance.project.organization if instance.project else instance.created_by.organizations.first(),
        project=instance.project,
        action=AuditLog.Action.CREATE if created else AuditLog.Action.UPDATE,
        resource_type='Document',
        resource_id=instance.id,
        resource_repr=f'{instance.project.key if instance.project else "Global"} - {instance.title}',
    )


@receiver(post_save, sender=DocumentVersion)
def document_version_post_save(sender, instance, created, **kwargs):
    """Handle document version creation."""
    pass


@receiver(post_save, sender=WikiPage)
def wiki_page_post_save(sender, instance, created, **kwargs):
    """Handle wiki page creation/update."""
    if created:
        AuditLog.objects.create(
            user=instance.created_by,
            organization=instance.project.organization,
            project=instance.project,
            action=AuditLog.Action.CREATE,
            resource_type='WikiPage',
            resource_id=instance.id,
            resource_repr=f'{instance.project.key} - {instance.title}',
        )


@receiver(post_save, sender=WikiPageVersion)
def wiki_page_version_post_save(sender, instance, created, **kwargs):
    """Handle wiki page version creation."""
    pass


@receiver(post_save, sender=DocumentComment)
def document_comment_post_save(sender, instance, created, **kwargs):
    """Handle document comment creation."""
    if created:
        # Notify mentions
        from accounts.models import User
        from notifications.models import Notification

        for user in instance.mentions.all():
            if user != instance.created_by:
                obj = instance.document or instance.wiki_page
                Notification.objects.create(
                    recipient=user,
                    actor=instance.created_by,
                    verb='mentioned you in a comment',
                    target=instance,
                    project=obj.project if obj else None,
                )