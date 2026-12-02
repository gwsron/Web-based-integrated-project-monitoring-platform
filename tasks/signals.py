"""
Signals for Tasks app.
"""
from django.db.models.signals import post_save, pre_delete
from django.dispatch import receiver
from tasks.models import Task, TaskComment, TaskAttachment, TimeEntry, KanbanBoard, KanbanColumn
from projects.models import ProjectActivity
from teams.models import Notification


@receiver(post_save, sender=Task)
def task_post_save(sender, instance, created, **kwargs):
    """Handle task creation/update."""
    if created:
        ProjectActivity.objects.create(
            project=instance.project,
            user=instance.created_by,
            activity_type='created',
            title=f'Task created: {instance.title}',
            description=f'Task "{instance.title}" was created by {instance.created_by.get_full_name() or instance.created_by.username}',
            related_task=instance,
        )
    else:
        # Check for status change
        try:
            old = Task.objects.get(pk=instance.pk)
            if old.status != instance.status:
                ProjectActivity.objects.create(
                    project=instance.project,
                    user=instance.updated_by if hasattr(instance, 'updated_by') else instance.created_by,
                    activity_type='status_changed',
                    title=f'Task status changed: {instance.title}',
                    description=f'Task "{instance.title}" status changed from {old.get_status_display()} to {instance.get_status_display()}',
                    related_task=instance,
                    metadata={'old_status': old.status, 'new_status': instance.status},
                )
        except Task.DoesNotExist:
            pass


@receiver(post_save, sender=TaskComment)
def task_comment_post_save(sender, instance, created, **kwargs):
    """Handle task comment creation."""
    if created:
        ProjectActivity.objects.create(
            project=instance.task.project,
            user=instance.author,
            activity_type='commented',
            title=f'Comment added to: {instance.task.title}',
            description=f'{instance.author.get_full_name() or instance.author.username} commented on task "{instance.task.title}"',
            related_task=instance.task,
        )


@receiver(post_save, sender=TaskAttachment)
def task_attachment_post_save(sender, instance, created, **kwargs):
    """Handle task attachment upload."""
    if created:
        ProjectActivity.objects.create(
            project=instance.task.project,
            user=instance.uploaded_by,
            activity_type='file_uploaded',
            title=f'File uploaded: {instance.name}',
            description=f'{instance.uploaded_by.get_full_name() or instance.uploaded_by.username} uploaded "{instance.name}" to task "{instance.task.title}"',
            related_task=instance.task,
        )


@receiver(post_save, sender=TimeEntry)
def time_entry_post_save(sender, instance, created, **kwargs):
    """Handle time entry creation."""
    if created:
        ProjectActivity.objects.create(
            project=instance.task.project,
            user=instance.user,
            activity_type='time_logged',
            title=f'Time logged: {instance.hours}h on {instance.task.title}',
            description=f'{instance.user.get_full_name() or instance.user.username} logged {instance.hours} hours on task "{instance.task.title}"',
            related_task=instance.task,
        )


@receiver(post_save, sender=KanbanBoard)
def kanban_board_post_save(sender, instance, created, **kwargs):
    """Handle Kanban board creation."""
    if created:
        ProjectActivity.objects.create(
            project=instance.project,
            user=instance.project.owner,
            activity_type='board_created',
            title=f'Kanban board created: {instance.name}',
            description=f'Kanban board "{instance.name}" was created for project',
        )


@receiver(post_save, sender=KanbanColumn)
def kanban_column_post_save(sender, instance, created, **kwargs):
    """Handle Kanban column creation."""
    if created:
        ProjectActivity.objects.create(
            project=instance.board.project,
            user=instance.board.project.owner,
            activity_type='column_created',
            title=f'Column added: {instance.name}',
            description=f'Column "{instance.name}" was added to board "{instance.board.name}"',
        )