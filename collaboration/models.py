"""
Collaboration models for Project Monitoring Platform.
Comments, Mentions, Notifications, Activity Feed, Reactions, etc.
"""
import uuid
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from django.conf import settings
from model_utils.models import TimeStampedModel
from simple_history.models import HistoricalRecords
from core.models import (
    UUIDModel, TimeStampedUUIDModel, SoftDeleteModel, OwnedModel,
    ProjectMixin, BaseModel, ProjectBaseModel, OrganizationMixin
)
from projects.models import Project, Task
from accounts.models import User, Organization, Team


class Comment(TimeStampedUUIDModel, SoftDeleteModel, OwnedModel, ProjectMixin):
    """Generic comment on any object."""

    # Content
    content = models.TextField(_('content'))
    content_html = models.TextField(_('content HTML'), blank=True)

    # Polymorphic relation
    content_type = models.ForeignKey(
        'contenttypes.ContentType',
        on_delete=models.CASCADE,
    )
    object_id = models.UUIDField(db_index=True)

    # Thread support
    parent = models.ForeignKey(
        'self',
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='replies',
    )

    # Mentions
    mentions = models.ManyToManyField(User, related_name='mentioned_in_comments', blank=True)

    # Reactions
    reactions = models.JSONField(_('reactions'), default=dict, blank=True)

    # Edit tracking
    edited_at = models.DateTimeField(_('edited at'), null=True, blank=True)
    edited_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='edited_comments',
    )

    # Pinning
    is_pinned = models.BooleanField(_('pinned'), default=False)
    pinned_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='pinned_comments',
    )
    pinned_at = models.DateTimeField(_('pinned at'), null=True, blank=True)

    # Resolution (for task comments)
    is_resolved = models.BooleanField(_('resolved'), default=False)
    resolved_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='resolved_comments',
    )
    resolved_at = models.DateTimeField(_('resolved at'), null=True, blank=True)

    history = HistoricalRecords()

    class Meta:
        verbose_name = _('comment')
        verbose_name_plural = _('comments')
        ordering = ['created']
        indexes = [
            models.Index(fields=['content_type', 'object_id']),
            models.Index(fields=['created_by']),
            models.Index(fields=['parent']),
        ]

    def __str__(self):
        return f'Comment by {self.created_by} on {self.content_type}#{self.object_id}'


class Mention(TimeStampedUUIDModel):
    """User mention in content."""

    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='mentions',
    )

    # Source
    content_type = models.ForeignKey(
        'contenttypes.ContentType',
        on_delete=models.CASCADE,
    )
    object_id = models.UUIDField(db_index=True)

    # Context
    mentioned_by = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='mentions_created',
    )
    context = models.TextField(_('context'), blank=True)  # Snippet of content

    # Read status
    is_read = models.BooleanField(_('read'), default=False)
    read_at = models.DateTimeField(_('read at'), null=True, blank=True)

    class Meta:
        verbose_name = _('mention')
        verbose_name_plural = _('mentions')
        ordering = ['-created']
        indexes = [
            models.Index(fields=['user', 'is_read']),
            models.Index(fields=['content_type', 'object_id']),
        ]

    def __str__(self):
        return f'{self.mentioned_by} mentioned {self.user}'


class Notification(TimeStampedUUIDModel):
    """Notification for user."""

    class Level(models.TextChoices):
        INFO = 'info', _('Info')
        SUCCESS = 'success', _('Success')
        WARNING = 'warning', _('Warning')
        ERROR = 'error', _('Error')

    class Type(models.TextChoices):
        ASSIGNED = 'assigned', _('Assigned')
        MENTIONED = 'mentioned', _('Mentioned')
        COMMENTED = 'commented', _('Commented')
        STATUS_CHANGED = 'status_changed', _('Status Changed')
        TASK_CREATED = 'task_created', _('Task Created')
        TASK_UPDATED = 'task_updated', _('Task Updated')
        SPRINT_STARTED = 'sprint_started', _('Sprint Started')
        SPRINT_ENDED = 'sprint_ended', _('Sprint Ended')
        DEADLINE_APPROACHING = 'deadline_approaching', _('Deadline Approaching')
        OVERDUE = 'overdue', _('Overdue')
        APPROVAL_REQUESTED = 'approval_requested', _('Approval Requested')
        APPROVAL_APPROVED = 'approval_approved', _('Approval Approved')
        APPROVAL_REJECTED = 'approval_rejected', _('Approval Rejected')
        DOCUMENT_SHARED = 'document_shared', _('Document Shared')
        INVITATION = 'invitation', _('Invitation')
        SYSTEM = 'system', _('System')
        CUSTOM = 'custom', _('Custom')

    recipient = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='notifications',
    )

    # Actor
    actor = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='notifications_acted',
    )

    # Notification details
    type = models.CharField(_('type'), max_length=30, choices=Type.choices)
    level = models.CharField(_('level'), max_length=10, choices=Level.choices, default=Level.INFO)
    verb = models.CharField(_('verb'), max_length=255)
    description = models.TextField(_('description'), blank=True)

    # Target object
    target_content_type = models.ForeignKey(
        'contenttypes.ContentType',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='notification_targets',
    )
    target_object_id = models.UUIDField(null=True, blank=True, db_index=True)

    # Action object (e.g., comment)
    action_content_type = models.ForeignKey(
        'contenttypes.ContentType',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='notification_actions',
    )
    action_object_id = models.UUIDField(null=True, blank=True)

    # Project context
    project = models.ForeignKey(
        Project,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='notifications',
    )

    # URLs
    action_url = models.CharField(_('action URL'), max_length=500, blank=True)

    # Read status
    unread = models.BooleanField(_('unread'), default=True, db_index=True)
    read_at = models.DateTimeField(_('read at'), null=True, blank=True)

    # Email sent
    email_sent = models.BooleanField(_('email sent'), default=False)
    email_sent_at = models.DateTimeField(_('email sent at'), null=True, blank=True)

    class Meta:
        verbose_name = _('notification')
        verbose_name_plural = _('notifications')
        ordering = ['-created']
        indexes = [
            models.Index(fields=['recipient', 'unread']),
            models.Index(fields=['recipient', 'created']),
            models.Index(fields=['project', 'created']),
        ]

    def __str__(self):
        return f'{self.recipient} - {self.verb}'

    def mark_as_read(self):
        if self.unread:
            self.unread = False
            self.read_at = timezone.now()
            self.save(update_fields=['unread', 'read_at', 'modified'])


class NotificationPreference(TimeStampedModel, UUIDModel):
    """User notification preferences."""

    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name='notification_preferences',
    )

    # Email preferences
    email_on_assign = models.BooleanField(_('email on assign'), default=True)
    email_on_mention = models.BooleanField(_('email on mention'), default=True)
    email_on_comment = models.BooleanField(_('email on comment'), default=True)
    email_on_status_change = models.BooleanField(_('email on status change'), default=False)
    email_daily_summary = models.BooleanField(_('email daily summary'), default=False)
    email_weekly_digest = models.BooleanField(_('email weekly digest'), default=True)

    # Push preferences
    push_on_assign = models.BooleanField(_('push on assign'), default=True)
    push_on_mention = models.BooleanField(_('push on mention'), default=True)
    push_on_comment = models.BooleanField(_('push on comment'), default=False)
    push_on_status_change = models.BooleanField(_('push on status change'), default=False)

    # In-app preferences
    in_app_on_assign = models.BooleanField(_('in-app on assign'), default=True)
    in_app_on_mention = models.BooleanField(_('in-app on mention'), default=True)
    in_app_on_comment = models.BooleanField(_('in-app on comment'), default=True)
    in_app_on_status_change = models.BooleanField(_('in-app on status change'), default=True)

    # Frequency
    digest_frequency = models.CharField(
        _('digest frequency'),
        max_length=20,
        choices=[
            ('realtime', _('Real-time')),
            ('hourly', _('Hourly')),
            ('daily', _('Daily')),
            ('weekly', _('Weekly')),
            ('never', _('Never')),
        ],
        default='realtime',
    )

    class Meta:
        verbose_name = _('notification preference')
        verbose_name_plural = _('notification preferences')

    def __str__(self):
        return f'Preferences for {self.user}'


class Reaction(TimeStampedUUIDModel):
    """Reaction (emoji) on content."""

    # Standard emoji shortcodes
    EMOJI_CHOICES = [
        ('👍', 'Thumbs Up'),
        ('👎', 'Thumbs Down'),
        ('❤️', 'Heart'),
        ('🎉', 'Party'),
        ('😂', 'Laugh'),
        ('😮', 'Surprise'),
        ('😢', 'Sad'),
        ('😡', 'Angry'),
        ('👀', 'Eyes'),
        ('🚀', 'Rocket'),
        ('✅', 'Check'),
        ('❌', 'Cross'),
        ('🔥', 'Fire'),
        ('💡', 'Lightbulb'),
        ('🎯', 'Target'),
        ('📌', 'Pin'),
    ]

    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='reactions',
    )

    # Target
    content_type = models.ForeignKey(
        'contenttypes.ContentType',
        on_delete=models.CASCADE,
    )
    object_id = models.UUIDField(db_index=True)

    emoji = models.CharField(_('emoji'), max_length=10, choices=EMOJI_CHOICES)

    class Meta:
        verbose_name = _('reaction')
        verbose_name_plural = _('reactions')
        unique_together = [['user', 'content_type', 'object_id', 'emoji']]
        indexes = [
            models.Index(fields=['content_type', 'object_id']),
        ]

    def __str__(self):
        return f'{self.user} reacted {self.emoji} to {self.content_type}#{self.object_id}'


class Activity(TimeStampedUUIDModel):
    """Activity feed entry (using actstream or custom)."""

    # Actor
    actor = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='activities',
    )

    # Verb
    verb = models.CharField(_('verb'), max_length=255)

    # Target
    target_content_type = models.ForeignKey(
        'contenttypes.ContentType',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='activity_targets',
    )
    target_object_id = models.UUIDField(null=True, blank=True, db_index=True)

    # Action object
    action_content_type = models.ForeignKey(
        'contenttypes.ContentType',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='activity_actions',
    )
    action_object_id = models.UUIDField(null=True, blank=True)

    # Project context
    project = models.ForeignKey(
        Project,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='activities',
    )

    # Organization context
    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='activities',
    )

    # Data
    data = models.JSONField(_('data'), default=dict, blank=True)

    # Public visibility
    is_public = models.BooleanField(_('public'), default=True)

    class Meta:
        verbose_name = _('activity')
        verbose_name_plural = _('activities')
        ordering = ['-created']
        indexes = [
            models.Index(fields=['actor', 'created']),
            models.Index(fields=['target_content_type', 'target_object_id']),
            models.Index(fields=['project', 'created']),
            models.Index(fields=['organization', 'created']),
        ]

    def __str__(self):
        return f'{self.actor} {self.verb} {self.target_content_type}#{self.target_object_id}'


class Watch(TimeStampedUUIDModel):
    """User watching an object for notifications."""

    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='watches',
    )

    # Watched object
    content_type = models.ForeignKey(
        'contenttypes.ContentType',
        on_delete=models.CASCADE,
    )
    object_id = models.UUIDField(db_index=True)

    # Notification types
    notify_on_comment = models.BooleanField(_('notify on comment'), default=True)
    notify_on_update = models.BooleanField(_('notify on update'), default=True)
    notify_on_status_change = models.BooleanField(_('notify on status change'), default=False)

    class Meta:
        verbose_name = _('watch')
        verbose_name_plural = _('watches')
        unique_together = [['user', 'content_type', 'object_id']]
        indexes = [
            models.Index(fields=['user', 'content_type']),
        ]

    def __str__(self):
        return f'{self.user} watching {self.content_type}#{self.object_id}'


class Announcement(TimeStampedUUIDModel, OwnedModel, OrganizationMixin, ProjectMixin):
    """Organization/project announcement."""

    class Priority(models.TextChoices):
        LOW = 'low', _('Low')
        NORMAL = 'normal', _('Normal')
        HIGH = 'high', _('High')
        CRITICAL = 'critical', _('Critical')

    title = models.CharField(_('title'), max_length=255)
    content = models.TextField(_('content'))
    content_html = models.TextField(_('content HTML'), blank=True)

    priority = models.CharField(_('priority'), max_length=10, choices=Priority.choices, default=Priority.NORMAL)

    # Visibility
    is_published = models.BooleanField(_('published'), default=False)
    published_at = models.DateTimeField(_('published at'), null=True, blank=True)
    expires_at = models.DateTimeField(_('expires at'), null=True, blank=True)

    # Target audience
    target_users = models.ManyToManyField(User, related_name='announcements', blank=True)
    target_teams = models.ManyToManyField(Team, related_name='announcements', blank=True)
    target_roles = models.JSONField(_('target roles'), default=list, blank=True)

    # Dismissible
    dismissible = models.BooleanField(_('dismissible'), default=True)

    class Meta:
        verbose_name = _('announcement')
        verbose_name_plural = _('announcements')
        ordering = ['-published_at', '-created']

    def __str__(self):
        return self.title


class AnnouncementRead(TimeStampedModel):
    """Track announcement reads."""

    announcement = models.ForeignKey(
        Announcement,
        on_delete=models.CASCADE,
        related_name='reads',
    )
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='announcement_reads',
    )

    class Meta:
        unique_together = [['announcement', 'user']]

    def __str__(self):
        return f'{self.user} read {self.announcement}'


# Import at bottom
from django.contrib.contenttypes.models import ContentType