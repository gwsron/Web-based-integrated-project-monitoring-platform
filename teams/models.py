"""
Models for Teams and User Management.
"""
from django.db import models
from django.contrib.auth.models import AbstractUser
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


class User(AbstractUser):
    """
    Custom user model with additional profile fields.
    """
    email = models.EmailField(_('email address'), unique=True)
    
    # Profile
    avatar = models.ImageField(upload_to='avatars/', blank=True, null=True)
    bio = models.TextField(blank=True)
    phone = models.CharField(max_length=20, blank=True)
    timezone = models.CharField(max_length=50, default='UTC')
    language = models.CharField(max_length=10, default='en')
    
    # Preferences
    email_notifications = models.BooleanField(default=True)
    push_notifications = models.BooleanField(default=True)
    weekly_digest = models.BooleanField(default=True)
    
    # Status
    is_online = models.BooleanField(default=False)
    last_seen = models.DateTimeField(null=True, blank=True)
    status_message = models.CharField(max_length=200, blank=True)
    
    # 3D Dashboard preferences
    dashboard_theme = models.CharField(
        max_length=20,
        choices=[
            ('light', 'Light'),
            ('dark', 'Dark'),
            ('auto', 'Auto'),
        ],
        default='auto'
    )
    dashboard_layout = models.JSONField(default=dict, blank=True)
    
    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['username']
    
    class Meta:
        db_table = 'users'
        verbose_name = _('User')
        verbose_name_plural = _('Users')
    
    def __str__(self):
        return self.get_full_name() or self.username
    
    def get_absolute_url(self):
        from django.urls import reverse
        return reverse('teams:profile', kwargs={'pk': self.pk})
    
    @property
    def initials(self):
        """Get user initials for avatar fallback."""
        if self.first_name and self.last_name:
            return f"{self.first_name[0]}{self.last_name[0]}".upper()
        return self.username[:2].upper()


class Team(models.Model):
    """
    Team/Organization model.
    """
    name = models.CharField(max_length=100)
    slug = models.SlugField(max_length=100, unique=True)
    description = models.TextField(blank=True)
    logo = models.ImageField(upload_to='team_logos/', blank=True, null=True)
    
    # Ownership
    owner = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        related_name='owned_teams'
    )
    
    # Settings
    is_public = models.BooleanField(default=False)
    allow_member_invites = models.BooleanField(default=True)
    default_member_role = models.CharField(
        max_length=20,
        choices=[
            ('member', 'Member'),
            ('admin', 'Admin'),
        ],
        default='member'
    )
    
    # 3D Visualization settings
    enable_3d_view = models.BooleanField(default=True)
    primary_color = models.CharField(max_length=7, default='#3b82f6')
    secondary_color = models.CharField(max_length=7, default='#8b5cf6')
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'teams'
        verbose_name = _('Team')
        verbose_name_plural = _('Teams')
        ordering = ['-created_at']
    
    def __str__(self):
        return self.name
    
    def get_absolute_url(self):
        from django.urls import reverse
        return reverse('teams:detail', kwargs={'pk': self.pk})
    
    @property
    def member_count(self):
        return self.memberships.count()
    
    @property
    def project_count(self):
        return self.projects.filter(is_active=True).count()


class Membership(models.Model):
    """
    Team membership with roles.
    """
    ROLE_CHOICES = [
        ('owner', 'Owner'),
        ('admin', 'Admin'),
        ('member', 'Member'),
        ('viewer', 'Viewer'),
    ]
    
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='memberships'
    )
    team = models.ForeignKey(
        Team,
        on_delete=models.CASCADE,
        related_name='memberships'
    )
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default='member')
    added_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        related_name='added_memberships'
    )
    
    joined_at = models.DateTimeField(auto_now_add=True)
    is_active = models.BooleanField(default=True)
    
    class Meta:
        db_table = 'memberships'
        unique_together = ['user', 'team']
        verbose_name = _('Membership')
        verbose_name_plural = _('Memberships')
    
    def __str__(self):
        return f"{self.user} - {self.team} ({self.get_role_display()})"
    
    @property
    def is_admin_or_owner(self):
        return self.role in ['admin', 'owner']
    
    @property
    def can_manage_team(self):
        return self.role in ['owner', 'admin']


class NotificationPreference(models.Model):
    """
    User notification preferences.
    """
    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name='notification_preferences'
    )
    
    # Email notifications
    email_task_assigned = models.BooleanField(default=True)
    email_task_updated = models.BooleanField(default=True)
    email_task_comment = models.BooleanField(default=True)
    email_project_invite = models.BooleanField(default=True)
    email_team_invite = models.BooleanField(default=True)
    email_mentions = models.BooleanField(default=True)
    email_weekly_digest = models.BooleanField(default=True)
    
    # Push/In-app notifications
    push_task_assigned = models.BooleanField(default=True)
    push_task_updated = models.BooleanField(default=True)
    push_task_comment = models.BooleanField(default=True)
    push_project_invite = models.BooleanField(default=True)
    push_team_invite = models.BooleanField(default=True)
    push_mentions = models.BooleanField(default=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'notification_preferences'
        verbose_name = _('Notification Preference')
        verbose_name_plural = _('Notification Preferences')
    
    def __str__(self):
        return f"Preferences for {self.user}"


class Notification(models.Model):
    """
    User notifications.
    """
    TYPE_CHOICES = [
        ('task_assigned', 'Task Assigned'),
        ('task_updated', 'Task Updated'),
        ('task_comment', 'Task Comment'),
        ('task_completed', 'Task Completed'),
        ('project_invite', 'Project Invite'),
        ('project_updated', 'Project Updated'),
        ('team_invite', 'Team Invite'),
        ('mention', 'Mention'),
        ('milestone_due', 'Milestone Due'),
        ('deadline_approaching', 'Deadline Approaching'),
        ('system', 'System'),
    ]
    
    recipient = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='notifications'
    )
    sender = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='sent_notifications'
    )
    
    notification_type = models.CharField(max_length=30, choices=TYPE_CHOICES)
    title = models.CharField(max_length=200)
    message = models.TextField()
    
    # Related objects (optional)
    related_project = models.ForeignKey(
        'projects.Project',
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='notifications'
    )
    related_task = models.ForeignKey(
        'tasks.Task',
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='notifications'
    )
    related_team = models.ForeignKey(
        Team,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='notifications'
    )
    
    # Action URL
    action_url = models.CharField(max_length=500, blank=True)
    action_text = models.CharField(max_length=50, blank=True)
    
    is_read = models.BooleanField(default=False)
    read_at = models.DateTimeField(null=True, blank=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        db_table = 'notifications'
        verbose_name = _('Notification')
        verbose_name_plural = _('Notifications')
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['recipient', 'is_read']),
            models.Index(fields=['recipient', 'created_at']),
        ]
    
    def __str__(self):
        return f"{self.recipient} - {self.title}"
    
    def mark_as_read(self):
        if not self.is_read:
            self.is_read = True
            self.read_at = timezone.now()
            self.save(update_fields=['is_read', 'read_at'])