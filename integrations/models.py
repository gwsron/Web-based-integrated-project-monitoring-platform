"""
Integration models for Project Monitoring Platform.
GitHub, GitLab, Jira, Slack, Teams, Calendar, Webhooks, etc.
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
from accounts.models import User, Organization


class Integration(TimeStampedUUIDModel, SoftDeleteModel, OwnedModel, OrganizationMixin, ProjectMixin):
    """Third-party integration configuration."""

    class Type(models.TextChoices):
        GITHUB = 'github', _('GitHub')
        GITLAB = 'gitlab', _('GitLab')
        JIRA = 'jira', _('Jira')
        SLACK = 'slack', _('Slack')
        TEAMS = 'teams', _('Microsoft Teams')
        CALENDAR = 'calendar', _('Calendar (Google/Outlook)')
        WEBHOOK = 'webhook', _('Generic Webhook')
        ASANA = 'asana', _('Asana')
        TRELLO = 'trello', _('Trello')
        CONFLUENCE = 'confluence', _('Confluence')
        DATADOG = 'datadog', _('Datadog')
        SENTRY = 'sentry', _('Sentry')

    class Status(models.TextChoices):
        PENDING = 'pending', _('Pending')
        ACTIVE = 'active', _('Active')
        ERROR = 'error', _('Error')
        DISABLED = 'disabled', _('Disabled')
        EXPIRED = 'expired', _('Expired')

    name = models.CharField(_('name'), max_length=255)
    integration_type = models.CharField(_('type'), max_length=20, choices=Type.choices)
    status = models.CharField(_('status'), max_length=20, choices=Status.choices, default=Status.PENDING, db_index=True)

    # Configuration (encrypted sensitive data)
    config = models.JSONField(_('config'), default=dict, blank=True, help_text='Non-sensitive configuration')
    credentials = models.JSONField(_('credentials'), default=dict, blank=True, help_text='Encrypted credentials')

    # OAuth tokens
    access_token = models.TextField(_('access token'), blank=True)
    refresh_token = models.TextField(_('refresh token'), blank=True)
    token_expires_at = models.DateTimeField(_('token expires at'), null=True, blank=True)

    # Sync settings
    auto_sync = models.BooleanField(_('auto sync'), default=True)
    sync_interval = models.PositiveIntegerField(_('sync interval (minutes)'), default=30)
    last_synced_at = models.DateTimeField(_('last synced at'), null=True, blank=True)
    last_sync_status = models.CharField(_('last sync status'), max_length=20, blank=True)
    last_sync_error = models.TextField(_('last sync error'), blank=True)

    # Field mappings
    field_mappings = models.JSONField(_('field mappings'), default=dict, blank=True)

    # Filters
    sync_filters = models.JSONField(_('sync filters'), default=dict, blank=True)

    # Webhook URL (for receiving events)
    webhook_url = models.URLField(_('webhook URL'), blank=True)
    webhook_secret = models.CharField(_('webhook secret'), max_length=255, blank=True)

    history = HistoricalRecords()

    class Meta:
        verbose_name = _('integration')
        verbose_name_plural = _('integrations')
        ordering = ['organization', 'integration_type', 'name']
        indexes = [
            models.Index(fields=['organization', 'integration_type', 'status']),
            models.Index(fields=['project', 'integration_type']),
            models.Index(fields=['status']),
        ]

    def __str__(self):
        return f'{self.name} ({self.get_integration_type_display()})'

    @property
    def is_token_expired(self):
        if self.token_expires_at:
            return timezone.now() >= self.token_expires_at
        return False


class IntegrationSyncLog(TimeStampedUUIDModel):
    """Integration sync log."""

    class Status(models.TextChoices):
        STARTED = 'started', _('Started')
        COMPLETED = 'completed', _('Completed')
        FAILED = 'failed', _('Failed')
        PARTIAL = 'partial', _('Partial')

    integration = models.ForeignKey(
        Integration,
        on_delete=models.CASCADE,
        related_name='sync_logs',
    )

    status = models.CharField(_('status'), max_length=20, choices=Status.choices, default=Status.STARTED)
    started_at = models.DateTimeField(_('started at'), default=timezone.now)
    completed_at = models.DateTimeField(_('completed at'), null=True, blank=True)
    duration = models.DurationField(_('duration'), null=True, blank=True)

    # Stats
    items_processed = models.PositiveIntegerField(_('items processed'), default=0)
    items_created = models.PositiveIntegerField(_('items created'), default=0)
    items_updated = models.PositiveIntegerField(_('items updated'), default=0)
    items_deleted = models.PositiveIntegerField(_('items deleted'), default=0)
    items_failed = models.PositiveIntegerField(_('items failed'), default=0)

    # Errors
    errors = models.JSONField(_('errors'), default=list, blank=True)

    class Meta:
        verbose_name = _('integration sync log')
        verbose_name_plural = _('integration sync logs')
        ordering = ['-started_at']

    def __str__(self):
        return f'{self.integration.name} - {self.status} ({self.started_at})'


class GitRepository(TimeStampedUUIDModel, ProjectMixin):
    """Git repository linked to project."""

    class Provider(models.TextChoices):
        GITHUB = 'github', _('GitHub')
        GITLAB = 'gitlab', _('GitLab')
        BITBUCKET = 'bitbucket', _('Bitbucket')
        AZURE_DEVOPS = 'azure_devops', _('Azure DevOps')

    integration = models.ForeignKey(
        Integration,
        on_delete=models.CASCADE,
        related_name='repositories',
    )

    provider = models.CharField(_('provider'), max_length=20, choices=Provider.choices)
    external_id = models.CharField(_('external ID'), max_length=100)
    name = models.CharField(_('name'), max_length=255)
    full_name = models.CharField(_('full name'), max_length=500)
    url = models.URLField(_('URL'))
    clone_url = models.URLField(_('clone URL'))
    ssh_url = models.URLField(_('SSH URL'), blank=True)

    # Default branch
    default_branch = models.CharField(_('default branch'), max_length=100, default='main')

    # Stats
    stars = models.PositiveIntegerField(_('stars'), default=0)
    forks = models.PositiveIntegerField(_('forks'), default=0)
    open_issues = models.PositiveIntegerField(_('open issues'), default=0)

    # Sync
    last_synced_at = models.DateTimeField(_('last synced at'), null=True, blank=True)
    is_active = models.BooleanField(_('active'), default=True)

    class Meta:
        verbose_name = _('git repository')
        verbose_name_plural = _('git repositories')
        unique_together = [['integration', 'external_id']]
        ordering = ['project', 'name']

    def __str__(self):
        return self.full_name


class GitCommit(TimeStampedUUIDModel, ProjectMixin):
    """Git commit linked to tasks."""

    repository = models.ForeignKey(
        GitRepository,
        on_delete=models.CASCADE,
        related_name='commits',
    )

    sha = models.CharField(_('SHA'), max_length=64)
    message = models.TextField(_('message'))
    author_name = models.CharField(_('author name'), max_length=255)
    author_email = models.EmailField(_('author email'))
    author_date = models.DateTimeField(_('author date'))
    committer_name = models.CharField(_('committer name'), max_length=255)
    committer_email = models.EmailField(_('committer email'))
    committer_date = models.DateTimeField(_('committer date'))

    # URLs
    url = models.URLField(_('URL'))

    # Stats
    additions = models.PositiveIntegerField(_('additions'), default=0)
    deletions = models.PositiveIntegerField(_('deletions'), default=0)
    files_changed = models.PositiveIntegerField(_('files changed'), default=0)

    # Linked tasks
    tasks = models.ManyToManyField(Task, related_name='commits', blank=True)

    class Meta:
        verbose_name = _('git commit')
        verbose_name_plural = _('git commits')
        ordering = ['-author_date']
        indexes = [
            models.Index(fields=['repository', 'sha']),
            models.Index(fields=['author_date']),
        ]

    def __str__(self):
        return f'{self.sha[:8]} - {self.message[:50]}'


class GitPullRequest(TimeStampedUUIDModel, ProjectMixin):
    """Git pull/merge request linked to tasks."""

    class State(models.TextChoices):
        OPEN = 'open', _('Open')
        CLOSED = 'closed', _('Closed')
        MERGED = 'merged', _('Merged')
        DRAFT = 'draft', _('Draft')

    repository = models.ForeignKey(
        GitRepository,
        on_delete=models.CASCADE,
        related_name='pull_requests',
    )

    external_id = models.PositiveIntegerField(_('external ID'))
    number = models.PositiveIntegerField(_('number'))
    title = models.CharField(_('title'), max_length=500)
    body = models.TextField(_('body'), blank=True)
    state = models.CharField(_('state'), max_length=20, choices=State.choices, default=State.OPEN)

    # Branch info
    head_ref = models.CharField(_('head ref'), max_length=255)
    head_sha = models.CharField(_('head SHA'), max_length=64)
    base_ref = models.CharField(_('base ref'), max_length=255)
    base_sha = models.CharField(_('base SHA'), max_length=64)

    # Author
    author_name = models.CharField(_('author name'), max_length=255)
    author_email = models.EmailField(_('author email'))

    # Dates
    created_at = models.DateTimeField(_('created at'))
    updated_at = models.DateTimeField(_('updated at'))
    closed_at = models.DateTimeField(_('closed at'), null=True, blank=True)
    merged_at = models.DateTimeField(_('merged at'), null=True, blank=True)

    # URLs
    url = models.URLField(_('URL'))
    diff_url = models.URLField(_('diff URL'), blank=True)
    patch_url = models.URLField(_('patch URL'), blank=True)

    # Stats
    additions = models.PositiveIntegerField(_('additions'), default=0)
    deletions = models.PositiveIntegerField(_('deletions'), default=0)
    changed_files = models.PositiveIntegerField(_('changed files'), default=0)
    commits = models.PositiveIntegerField(_('commits'), default=0)
    comments = models.PositiveIntegerField(_('comments'), default=0)
    review_comments = models.PositiveIntegerField(_('review comments'), default=0)

    # Linked tasks
    tasks = models.ManyToManyField(Task, related_name='pull_requests', blank=True)

    # Review status
    is_draft = models.BooleanField(_('draft'), default=False)
    mergeable = models.BooleanField(_('mergeable'), null=True)
    mergeable_state = models.CharField(_('mergeable state'), max_length=50, blank=True)

    class Meta:
        verbose_name = _('pull request')
        verbose_name_plural = _('pull requests')
        unique_together = [['repository', 'external_id']]
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['repository', 'number']),
            models.Index(fields=['state']),
        ]

    def __str__(self):
        return f'#{self.number} - {self.title}'


class GitBranch(TimeStampedUUIDModel, ProjectMixin):
    """Git branch."""

    repository = models.ForeignKey(
        GitRepository,
        on_delete=models.CASCADE,
        related_name='branches',
    )

    name = models.CharField(_('name'), max_length=255)
    sha = models.CharField(_('SHA'), max_length=64)
    is_protected = models.BooleanField(_('protected'), default=False)
    is_default = models.BooleanField(_('default'), default=False)

    class Meta:
        verbose_name = _('git branch')
        verbose_name_plural = _('git branches')
        unique_together = [['repository', 'name']]
        ordering = ['repository', 'name']

    def __str__(self):
        return f'{self.repository.name} - {self.name}'


class JiraInstance(TimeStampedUUIDModel, OrganizationMixin):
    """Jira instance configuration."""

    name = models.CharField(_('name'), max_length=255)
    url = models.URLField(_('URL'))
    username = models.CharField(_('username'), max_length=255)
    password = models.CharField(_('password'), max_length=255, blank=True)  # Encrypted
    api_token = models.CharField(_('API token'), max_length=255, blank=True)  # Encrypted

    # OAuth
    consumer_key = models.CharField(_('consumer key'), max_length=255, blank=True)
    private_key = models.TextField(_('private key'), blank=True)  # Encrypted

    # Settings
    verify_ssl = models.BooleanField(_('verify SSL'), default=True)
    is_active = models.BooleanField(_('active'), default=True)

    class Meta:
        verbose_name = _('Jira instance')
        verbose_name_plural = _('Jira instances')
        ordering = ['organization', 'name']

    def __str__(self):
        return self.name


class JiraProject(TimeStampedUUIDModel, ProjectMixin):
    """Jira project linked to project."""

    integration = models.ForeignKey(
        Integration,
        on_delete=models.CASCADE,
        related_name='jira_projects',
    )

    jira_instance = models.ForeignKey(
        JiraInstance,
        on_delete=models.CASCADE,
        related_name='jira_projects',
    )

    key = models.CharField(_('key'), max_length=20)
    name = models.CharField(_('name'), max_length=255)
    description = models.TextField(_('description'), blank=True)
    url = models.URLField(_('URL'))

    # Project type
    project_type = models.CharField(_('project type'), max_length=50, blank=True)
    lead = models.CharField(_('lead'), max_length=255, blank=True)

    # Sync
    last_synced_at = models.DateTimeField(_('last synced at'), null=True, blank=True)
    is_active = models.BooleanField(_('active'), default=True)

    class Meta:
        verbose_name = _('Jira project')
        verbose_name_plural = _('Jira projects')
        unique_together = [['integration', 'key']]
        ordering = ['project', 'key']

    def __str__(self):
        return f'{self.key} - {self.name}'


class JiraIssue(TimeStampedUUIDModel, ProjectMixin):
    """Jira issue linked to tasks."""

    jira_project = models.ForeignKey(
        JiraProject,
        on_delete=models.CASCADE,
        related_name='issues',
    )

    external_id = models.CharField(_('external ID'), max_length=100)
    key = models.CharField(_('key'), max_length=50)
    summary = models.CharField(_('summary'), max_length=500)
    description = models.TextField(_('description'), blank=True)
    issue_type = models.CharField(_('issue type'), max_length=100)
    status = models.CharField(_('status'), max_length=100)
    priority = models.CharField(_('priority'), max_length=50)
    resolution = models.CharField(_('resolution'), max_length=100, blank=True)

    # People
    reporter = models.CharField(_('reporter'), max_length=255, blank=True)
    assignee = models.CharField(_('assignee'), max_length=255, blank=True)

    # Dates
    created_at = models.DateTimeField(_('created at'))
    updated_at = models.DateTimeField(_('updated at'))
    resolved_at = models.DateTimeField(_('resolved at'), null=True, blank=True)

    # URLs
    url = models.URLField(_('URL'))

    # Linked tasks
    tasks = models.ManyToManyField(Task, related_name='jira_issues', blank=True)

    # Custom fields
    custom_fields = models.JSONField(_('custom fields'), default=dict, blank=True)

    class Meta:
        verbose_name = _('Jira issue')
        verbose_name_plural = _('Jira issues')
        unique_together = [['jira_project', 'external_id']]
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['jira_project', 'key']),
            models.Index(fields=['status']),
        ]

    def __str__(self):
        return f'{self.key} - {self.summary}'


class SlackInstallation(TimeStampedUUIDModel, OrganizationMixin):
    """Slack workspace installation."""

    team_id = models.CharField(_('team ID'), max_length=50, unique=True)
    team_name = models.CharField(_('team name'), max_length=255)
    bot_user_id = models.CharField(_('bot user ID'), max_length=50)
    bot_token = models.TextField(_('bot token'), blank=True)  # Encrypted
    user_token = models.TextField(_('user token'), blank=True)  # Encrypted

    # Scopes
    scopes = models.JSONField(_('scopes'), default=list, blank=True)

    # Settings
    is_active = models.BooleanField(_('active'), default=True)

    class Meta:
        verbose_name = _('Slack installation')
        verbose_name_plural = _('Slack installations')
        ordering = ['organization', 'team_name']

    def __str__(self):
        return f'{self.team_name} ({self.team_id})'


class SlackChannel(TimeStampedUUIDModel, ProjectMixin):
    """Slack channel linked to project."""

    installation = models.ForeignKey(
        SlackInstallation,
        on_delete=models.CASCADE,
        related_name='channels',
    )

    channel_id = models.CharField(_('channel ID'), max_length=50)
    name = models.CharField(_('name'), max_length=255)
    is_private = models.BooleanField(_('private'), default=False)
    is_archived = models.BooleanField(_('archived'), default=False)

    # Notifications
    notify_on_task_create = models.BooleanField(_('notify on task create'), default=False)
    notify_on_task_update = models.BooleanField(_('notify on task update'), default=False)
    notify_on_task_comment = models.BooleanField(_('notify on task comment'), default=False)
    notify_on_sprint_start = models.BooleanField(_('notify on sprint start'), default=True)
    notify_on_sprint_end = models.BooleanField(_('notify on sprint end'), default=True)
    notify_on_deadline = models.BooleanField(_('notify on deadline'), default=True)

    class Meta:
        verbose_name = _('Slack channel')
        verbose_name_plural = _('Slack channels')
        unique_together = [['installation', 'channel_id']]
        ordering = ['project', 'name']

    def __str__(self):
        return f'#{self.name}'


class TeamsInstallation(TimeStampedUUIDModel, OrganizationMixin):
    """Microsoft Teams installation."""

    tenant_id = models.CharField(_('tenant ID'), max_length=100, unique=True)
    tenant_name = models.CharField(_('tenant name'), max_length=255)
    client_id = models.CharField(_('client ID'), max_length=100)
    client_secret = models.CharField(_('client secret'), max_length=255, blank=True)  # Encrypted

    # Tokens
    access_token = models.TextField(_('access token'), blank=True)  # Encrypted
    refresh_token = models.TextField(_('refresh token'), blank=True)  # Encrypted
    token_expires_at = models.DateTimeField(_('token expires at'), null=True, blank=True)

    is_active = models.BooleanField(_('active'), default=True)

    class Meta:
        verbose_name = _('Teams installation')
        verbose_name_plural = _('Teams installations')
        ordering = ['organization', 'tenant_name']

    def __str__(self):
        return f'{self.tenant_name} ({self.tenant_id})'


class TeamsChannel(TimeStampedUUIDModel, ProjectMixin):
    """Teams channel linked to project."""

    installation = models.ForeignKey(
        TeamsInstallation,
        on_delete=models.CASCADE,
        related_name='channels',
    )

    channel_id = models.CharField(_('channel ID'), max_length=100)
    team_id = models.CharField(_('team ID'), max_length=100)
    name = models.CharField(_('name'), max_length=255)
    description = models.TextField(_('description'), blank=True)

    # Notifications
    notify_on_task_create = models.BooleanField(_('notify on task create'), default=False)
    notify_on_task_update = models.BooleanField(_('notify on task update'), default=False)
    notify_on_task_comment = models.BooleanField(_('notify on task comment'), default=False)
    notify_on_sprint_start = models.BooleanField(_('notify on sprint start'), default=True)
    notify_on_sprint_end = models.BooleanField(_('notify on sprint end'), default=True)
    notify_on_deadline = models.BooleanField(_('notify on deadline'), default=True)

    class Meta:
        verbose_name = _('Teams channel')
        verbose_name_plural = _('Teams channels')
        unique_together = [['installation', 'channel_id']]
        ordering = ['project', 'name']

    def __str__(self):
        return self.name


class CalendarIntegration(TimeStampedUUIDModel, OrganizationMixin):
    """Calendar integration (Google/Outlook)."""

    class Provider(models.TextChoices):
        GOOGLE = 'google', _('Google Calendar')
        OUTLOOK = 'outlook', _('Outlook Calendar')
        CALDAV = 'caldav', _('CalDAV')

    name = models.CharField(_('name'), max_length=255)
    provider = models.CharField(_('provider'), max_length=20, choices=Provider.choices)

    # OAuth
    client_id = models.CharField(_('client ID'), max_length=255)
    client_secret = models.CharField(_('client secret'), max_length=255, blank=True)  # Encrypted
    access_token = models.TextField(_('access token'), blank=True)  # Encrypted
    refresh_token = models.TextField(_('refresh token'), blank=True)  # Encrypted
    token_expires_at = models.DateTimeField(_('token expires at'), null=True, blank=True)

    # Settings
    calendar_id = models.CharField(_('calendar ID'), max_length=255, blank=True)
    sync_enabled = models.BooleanField(_('sync enabled'), default=True)
    sync_interval = models.PositiveIntegerField(_('sync interval (minutes)'), default=60)
    last_synced_at = models.DateTimeField(_('last synced at'), null=True, blank=True)

    is_active = models.BooleanField(_('active'), default=True)

    class Meta:
        verbose_name = _('calendar integration')
        verbose_name_plural = _('calendar integrations')
        ordering = ['organization', 'name']

    def __str__(self):
        return f'{self.name} ({self.get_provider_display()})'


class CalendarEvent(TimeStampedUUIDModel, ProjectMixin):
    """Calendar event linked to tasks/sprints."""

    calendar = models.ForeignKey(
        CalendarIntegration,
        on_delete=models.CASCADE,
        related_name='events',
    )

    external_id = models.CharField(_('external ID'), max_length=255)
    title = models.CharField(_('title'), max_length=500)
    description = models.TextField(_('description'), blank=True)

    # Time
    start_time = models.DateTimeField(_('start time'))
    end_time = models.DateTimeField(_('end time'))
    all_day = models.BooleanField(_('all day'), default=False)
    timezone = models.CharField(_('timezone'), max_length=50, default='UTC')

    # Recurrence
    recurrence_rule = models.TextField(_('recurrence rule'), blank=True)
    recurring_event_id = models.CharField(_('recurring event ID'), max_length=255, blank=True)

    # Attendees
    attendees = models.JSONField(_('attendees'), default=list, blank=True)
    organizer = models.CharField(_('organizer'), max_length=255, blank=True)

    # Links
    html_link = models.URLField(_('HTML link'), blank=True)

    # Linked objects
    task = models.ForeignKey(
        Task,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='calendar_events',
    )
    sprint = models.ForeignKey(
        'agile.Sprint',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='calendar_events',
    )

    class Meta:
        verbose_name = _('calendar event')
        verbose_name_plural = _('calendar events')
        unique_together = [['calendar', 'external_id']]
        ordering = ['start_time']
        indexes = [
            models.Index(fields=['calendar', 'start_time']),
            models.Index(fields=['task']),
            models.Index(fields=['sprint']),
        ]

    def __str__(self):
        return self.title


class WebhookEndpoint(TimeStampedUUIDModel, SoftDeleteModel, OwnedModel, OrganizationMixin, ProjectMixin):
    """Outgoing webhook endpoint."""

    name = models.CharField(_('name'), max_length=255)
    url = models.URLField(_('URL'))
    secret = models.CharField(_('secret'), max_length=255, blank=True)

    # Events to trigger
    events = models.JSONField(_('events'), default=list, help_text='List of event types to send')

    # Headers
    headers = models.JSONField(_('headers'), default=dict, blank=True)

    # Retry
    max_retries = models.PositiveIntegerField(_('max retries'), default=3)
    retry_interval = models.PositiveIntegerField(_('retry interval (seconds)'), default=60)

    # Status
    is_active = models.BooleanField(_('active'), default=True)
    consecutive_failures = models.PositiveIntegerField(_('consecutive failures'), default=0)
    last_success_at = models.DateTimeField(_('last success at'), null=True, blank=True)
    last_failure_at = models.DateTimeField(_('last failure at'), null=True, blank=True)
    last_failure_error = models.TextField(_('last failure error'), blank=True)

    class Meta:
        verbose_name = _('webhook endpoint')
        verbose_name_plural = _('webhook endpoints')
        ordering = ['organization', 'name']

    def __str__(self):
        return self.name


class WebhookDelivery(TimeStampedUUIDModel):
    """Webhook delivery log."""

    class Status(models.TextChoices):
        PENDING = 'pending', _('Pending')
        SENT = 'sent', _('Sent')
        FAILED = 'failed', _('Failed')

    endpoint = models.ForeignKey(
        WebhookEndpoint,
        on_delete=models.CASCADE,
        related_name='deliveries',
    )

    event_type = models.CharField(_('event type'), max_length=100)
    payload = models.JSONField(_('payload'))
    headers = models.JSONField(_('headers'), default=dict, blank=True)

    status = models.CharField(_('status'), max_length=20, choices=Status.choices, default=Status.PENDING)

    # Response
    response_status = models.PositiveIntegerField(_('response status'), null=True, blank=True)
    response_body = models.TextField(_('response body'), blank=True)
    response_headers = models.JSONField(_('response headers'), default=dict, blank=True)

    # Retry
    attempt = models.PositiveIntegerField(_('attempt'), default=1)
    next_retry_at = models.DateTimeField(_('next retry at'), null=True, blank=True)

    # Timing
    sent_at = models.DateTimeField(_('sent at'), null=True, blank=True)
    completed_at = models.DateTimeField(_('completed at'), null=True, blank=True)
    duration = models.DurationField(_('duration'), null=True, blank=True)

    error = models.TextField(_('error'), blank=True)

    class Meta:
        verbose_name = _('webhook delivery')
        verbose_name_plural = _('webhook deliveries')
        ordering = ['-created']
        indexes = [
            models.Index(fields=['endpoint', 'status']),
            models.Index(fields=['next_retry_at']),
        ]

    def __str__(self):
        return f'{self.endpoint.name} - {self.event_type} - {self.status}'


# Import at bottom
from django.db import models