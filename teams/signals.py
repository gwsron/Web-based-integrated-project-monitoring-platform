"""
Signals for Teams app.
"""
from django.db.models.signals import post_save, post_delete
from django.dispatch import receiver
from teams.models import Team, Membership, Notification
from projects.models import ProjectActivity


@receiver(post_save, sender=Team)
def team_post_save(sender, instance, created, **kwargs):
    """Handle team creation."""
    if created:
        ProjectActivity.objects.create(
            project=None,
            user=instance.owner,
            activity_type='team_created',
            title=f'Team created: {instance.name}',
            description=f'Team "{instance.name}" was created by {instance.owner.get_full_name() or instance.owner.username}',
        )


@receiver(post_save, sender=Membership)
def membership_post_save(sender, instance, created, **kwargs):
    """Handle membership changes."""
    if created:
        ProjectActivity.objects.create(
            project=None,
            user=instance.added_by,
            activity_type='member_added',
            title=f'Member added to team: {instance.user.get_full_name() or instance.user.username}',
            description=f'{instance.user.get_full_name() or instance.user.username} was added to team "{instance.team.name}" as {instance.get_role_display()}',
        )
    else:
        ProjectActivity.objects.create(
            project=None,
            user=instance.added_by,
            activity_type='member_role_changed',
            title=f'Member role changed: {instance.user.get_full_name() or instance.user.username}',
            description=f'{instance.user.get_full_name() or instance.user.username}\'s role in team "{instance.team.name}" changed to {instance.get_role_display()}',
        )


@receiver(post_delete, sender=Membership)
def membership_post_delete(sender, instance, **kwargs):
    """Handle membership deletion."""
    ProjectActivity.objects.create(
        project=None,
        user=instance.user,
        activity_type='member_removed',
        title=f'Removed from team: {instance.team.name}',
        description=f'You were removed from team "{instance.team.name}"',
    )