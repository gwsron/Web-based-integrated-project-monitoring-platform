"""
Signals for Accounts app.
"""
from django.db.models.signals import post_save, pre_save, post_delete, m2m_changed
from django.dispatch import receiver
from django.contrib.auth import get_user_model
from django.utils import timezone

User = get_user_model()


@receiver(post_save, sender=User)
def create_user_profile(sender, instance, created, **kwargs):
    """Create user profile on user creation."""
    if created:
        from accounts.models import UserProfile
        UserProfile.objects.get_or_create(user=instance)


@receiver(post_save, sender=User)
def create_default_organization(sender, instance, created, **kwargs):
    """Create default organization for new user (if configured)."""
    if created and getattr(settings, 'CREATE_DEFAULT_ORG', False):
        from accounts.models import Organization, Membership
        org = Organization.objects.create(
            name=f"{instance.get_full_name() or instance.email}'s Workspace",
            slug=f"{instance.username or instance.email.split('@')[0]}-workspace",
            owner=instance,
        )
        Membership.objects.create(
            user=instance,
            organization=org,
            role=Membership.Role.OWNER,
            joined_at=timezone.now(),
        )


@receiver(pre_save, sender=User)
def user_pre_save(sender, instance, **kwargs):
    """Normalize user data before save."""
    if instance.email:
        instance.email = instance.email.lower().strip()


@receiver(post_save, sender='accounts.Organization')
def organization_post_save(sender, instance, created, **kwargs):
    """Handle organization creation."""
    if created:
        # Log audit
        from accounts.models import AuditLog
        AuditLog.objects.create(
            user=instance.owner,
            organization=instance,
            action=AuditLog.Action.CREATE,
            resource_type='Organization',
            resource_id=instance.id,
            resource_repr=instance.name,
        )


@receiver(post_save, sender='accounts.Membership')
def membership_post_save(sender, instance, created, **kwargs):
    """Handle membership changes."""
    from core.signals import organization_created, organization_updated

    if created:
        organization_created.send(sender=sender, organization=instance.organization, user=instance.user)
    else:
        organization_updated.send(sender=sender, organization=instance.organization, user=instance.user)

    # Log audit
    from accounts.models import AuditLog
    AuditLog.objects.create(
        user=instance.user,
        organization=instance.organization,
        action=AuditLog.Action.CREATE if created else AuditLog.Action.UPDATE,
        resource_type='Membership',
        resource_id=instance.id,
        resource_repr=f'{instance.user} - {instance.role}',
        changes={'role': instance.role, 'is_active': instance.is_active},
    )


@receiver(post_delete, sender='accounts.Membership')
def membership_post_delete(sender, instance, **kwargs):
    """Handle membership deletion."""
    from accounts.models import AuditLog
    AuditLog.objects.create(
        organization=instance.organization,
        action=AuditLog.Action.DELETE,
        resource_type='Membership',
        resource_id=instance.id,
        resource_repr=f'{instance.user} - {instance.role}',
    )


@receiver(post_save, sender='accounts.Team')
def team_post_save(sender, instance, created, **kwargs):
    """Handle team creation."""
    from accounts.models import AuditLog
    AuditLog.objects.create(
        organization=instance.organization,
        action=AuditLog.Action.CREATE if created else AuditLog.Action.UPDATE,
        resource_type='Team',
        resource_id=instance.id,
        resource_repr=instance.name,
    )


@receiver(post_save, sender='accounts.ProjectMembership')
def project_membership_post_save(sender, instance, created, **kwargs):
    """Handle project membership changes."""
    from accounts.models import AuditLog
    AuditLog.objects.create(
        user=instance.user,
        organization=instance.project.organization,
        project=instance.project,
        action=AuditLog.Action.CREATE if created else AuditLog.Action.UPDATE,
        resource_type='ProjectMembership',
        resource_id=instance.id,
        resource_repr=f'{instance.user} - {instance.project} ({instance.role})',
    )


@receiver(post_save, sender='accounts.Invitation')
def invitation_post_save(sender, instance, created, **kwargs):
    """Handle invitation creation."""
    if created:
        # TODO: Send invitation email
        pass


@receiver(post_save, sender='accounts.APIKey')
def api_key_post_save(sender, instance, created, **kwargs):
    """Handle API key creation."""
    from accounts.models import AuditLog
    AuditLog.objects.create(
        user=instance.created_by,
        organization=instance.organization,
        action=AuditLog.Action.CREATE if created else AuditLog.Action.UPDATE,
        resource_type='APIKey',
        resource_id=instance.id,
        resource_repr=instance.name,
    )


# Signal for audit logging
def log_audit(user, organization, action, resource_type, resource_id, resource_repr, project=None, changes=None, request=None):
    """Log an audit entry."""
    from accounts.models import AuditLog

    ip_address = None
    user_agent = None
    if request:
        ip_address = request.META.get('REMOTE_ADDR')
        user_agent = request.META.get('HTTP_USER_AGENT', '')

    AuditLog.objects.create(
        user=user,
        organization=organization,
        project=project,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        resource_repr=resource_repr,
        changes=changes or {},
        ip_address=ip_address,
        user_agent=user_agent,
    )


# Import settings at bottom
from django.conf import settings