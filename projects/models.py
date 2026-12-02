"""
Project models for Project Monitoring Platform.
Project, Epic, Task, Sprint, Component, Version, Label, etc.
"""
import uuid
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from django.conf import settings
from model_utils.models import TimeStampedModel
from simple_history.models import HistoricalRecords
from mptt.models import MPTTModel, TreeForeignKey
from taggit.managers import TaggableManager
from core.models import (
    UUIDModel, TimeStampedUUIDModel, SoftDeleteModel, OwnedModel,
    OrganizationMixin, ProjectMixin, OrderedModel, NamedModel, NamedUUIDModel,
    StatusModel, PriorityModel, BaseModel, ProjectBaseModel
)
from accounts.models import User, Organization


class Project(TimeStampedUUIDModel, SoftDeleteModel, OwnedModel, OrganizationMixin, StatusModel, PriorityModel):
    """Project model."""

    class Methodology(models.TextChoices):
        SCRUM = 'scrum', _('Scrum')
        KANBAN = 'kanban', _('Kanban')
        WATERFALL = 'waterfall', _('Waterfall')
        HYBRID = 'hybrid', _('Hybrid')
        SHAPE_UP = 'shape_up', _('Shape Up')

    class Visibility(models.TextChoices):
        PRIVATE = 'private', _('Private')
        ORGANIZATION = 'organization', _('Organization Members')
        PUBLIC = 'public', _('Public')

    # Basic info
    name = models.CharField(_('name'), max_length=255)
    key = models.CharField(_('key'), max_length=10, unique=True, help_text='Short project code (e.g., PROJ)')
    description = models.TextField(_('description'), blank=True)
    slug = models.SlugField(_('slug'), max_length=255)

    # Organization & Owner
    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name='projects',
    )
    owner = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        related_name='owned_projects',
    )

    # Methodology & Settings
    methodology = models.CharField(_('methodology'), max_length=20, choices=Methodology.choices, default=Methodology.SCRUM)
    visibility = models.CharField(_('visibility'), max_length=20, choices=Visibility.choices, default=Visibility.PRIVATE)

    # Dates
    start_date = models.DateField(_('start date'), null=True, blank=True)
    end_date = models.DateField(_('end date'), null=True, blank=True)
    target_date = models.DateField(_('target date'), null=True, blank=True)

    # Status tracking
    status = models.CharField(
        _('status'),
        max_length=20,
        choices=StatusModel.Status.choices,
        default=StatusModel.Status.ACTIVE,
        db_index=True,
    )

    # Progress
    progress = models.DecimalField(_('progress'), max_digits=5, decimal_places=2, default=0)

    # Members
    members = models.ManyToManyField(
        User,
        through='accounts.ProjectMembership',
        related_name='projects',
        blank=True,
    )

    # Default values
    default_task_type = models.ForeignKey(
        'TaskType',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='default_for_projects',
    )
    default_assignee = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='default_assignee_projects',
    )

    # Integrations
    github_repo = models.CharField(_('GitHub repo'), max_length=255, blank=True)
    gitlab_project = models.CharField(_('GitLab project'), max_length=255, blank=True)
    jira_project_key = models.CharField(_('Jira project key'), max_length=20, blank=True)

    # Archive
    archived_at = models.DateTimeField(_('archived at'), null=True, blank=True)
    archived_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='archived_projects',
    )

    history = HistoricalRecords()

    class Meta:
        verbose_name = _('project')
        verbose_name_plural = _('projects')
        ordering = ['-created']
        indexes = [
            models.Index(fields=['organization', 'is_active']),
            models.Index(fields=['key']),
            models.Index(fields=['status']),
            models.Index(fields=['owner']),
        ]
        constraints = [
            models.UniqueConstraint(fields=['organization', 'key'], name='unique_project_key_per_org'),
            models.UniqueConstraint(fields=['organization', 'slug'], name='unique_project_slug_per_org'),
        ]

    def __str__(self):
        return f'{self.key}: {self.name}'

    def save(self, *args, **kwargs):
        # Generate slug from name if not set
        if not self.slug:
            self.slug = self._generate_unique_slug()

        # Generate key if not set
        if not self.key:
            self.key = self._generate_unique_key()

        # Update status based on dates
        if self.status == self.Status.ACTIVE:
            if self.end_date and self.end_date < timezone.now().date():
                self.status = self.Status.COMPLETED

        super().save(*args, **kwargs)

    def _generate_unique_slug(self):
        from core.utils import generate_slug
        base = self.name[:200]
        return generate_slug(base, Project, 'slug', 255)

    def _generate_unique_key(self):
        from core.utils import generate_unique_code
        # Use first letters of words in name
        words = self.name.split()
        if len(words) >= 2:
            prefix = ''.join(w[0].upper() for w in words[:3])
        else:
            prefix = self.name[:3].upper()
        return generate_unique_code(prefix, 3, Project, 'key')

    def get_absolute_url(self):
        from django.urls import reverse
        return reverse('projects:detail', kwargs={'pk': self.pk})

    @property
    def is_overdue(self):
        if self.end_date and self.status not in [self.Status.COMPLETED, self.Status.CANCELLED, self.Status.ARCHIVED]:
            return self.end_date < timezone.now().date()
        return False

    @property
    def days_remaining(self):
        if self.end_date:
            delta = self.end_date - timezone.now().date()
            return delta.days
        return None

    def update_progress(self):
        """Update project progress based on task completion."""
        from django.db.models import Count, Q
        tasks = self.tasks.filter(is_active=True)
        total = tasks.count()
        if total == 0:
            self.progress = 0
        else:
            completed = tasks.filter(status__in=[Task.Status.COMPLETED, Task.Status.CLOSED]).count()
            self.progress = round((completed / total) * 100, 2)
        self.save(update_fields=['progress', 'modified'])


class TaskType(NamedUUIDModel, OrganizationMixin, OrderedModel):
    """Task type (Story, Bug, Task, Epic, etc.)."""

    class Category(models.TextChoices):
        FEATURE = 'feature', _('Feature')
        BUG = 'bug', _('Bug')
        CHORE = 'chore', _('Chore')
        SPIKE = 'spike', _('Spike')
        EPIC = 'epic', _('Epic')
        STORY = 'story', _('Story')
        TASK = 'task', _('Task')
        SUBTASK = 'subtask', _('Sub-task')

    category = models.CharField(_('category'), max_length=20, choices=Category.choices, default=Category.TASK)
    icon = models.CharField(_('icon'), max_length=50, default='ticket')
    color = models.CharField(_('color'), max_length=7, default='#6366f1')
    is_default = models.BooleanField(_('default'), default=False)
    is_subtask = models.BooleanField(_('subtask'), default=False)

    # Workflow
    workflow = models.ForeignKey(
        'Workflow',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='task_types',
    )

    class Meta(NamedUUIDModel.Meta):
        verbose_name = _('task type')
        verbose_name_plural = _('task types')
        unique_together = [['slug', 'organization']]

    def __str__(self):
        return f'{self.name} ({self.category})'


class Workflow(TimeStampedUUIDModel, OrganizationMixin, OwnedModel):
    """Workflow definition for task statuses."""

    name = models.CharField(_('name'), max_length=255)
    description = models.TextField(_('description'), blank=True)
    is_default = models.BooleanField(_('default'), default=False)

    class Meta:
        verbose_name = _('workflow')
        verbose_name_plural = _('workflows')
        ordering = ['name']
        unique_together = [['name', 'organization']]

    def __str__(self):
        return self.name


class WorkflowStatus(TimeStampedUUIDModel, OrderedModel):
    """Status within a workflow."""

    workflow = models.ForeignKey(
        Workflow,
        on_delete=models.CASCADE,
        related_name='statuses',
    )
    name = models.CharField(_('name'), max_length=100)
    description = models.TextField(_('description'), blank=True)
    category = models.CharField(
        _('category'),
        max_length=20,
        choices=[
            ('todo', _('To Do')),
            ('in_progress', _('In Progress')),
            ('in_review', _('In Review')),
            ('done', _('Done')),
        ],
        default='todo',
    )
    color = models.CharField(_('color'), max_length=7, default='#6366f1')
    is_initial = models.BooleanField(_('initial'), default=False)
    is_final = models.BooleanField(_('final'), default=False)

    # Transitions
    transitions = models.JSONField(_('transitions'), default=list, help_text='List of status IDs this can transition to')

    class Meta:
        verbose_name = _('workflow status')
        verbose_name_plural = _('workflow statuses')
        ordering = ['workflow', 'order']

    def __str__(self):
        return f'{self.workflow.name} - {self.name}'


class Component(TimeStampedUUIDModel, ProjectMixin, NamedUUIDModel):
    """Project component/module."""

    lead = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='component_leads',
    )
    description = models.TextField(_('description'), blank=True)

    class Meta(NamedUUIDModel.Meta):
        verbose_name = _('component')
        verbose_name_plural = _('components')
        unique_together = [['slug', 'project']]

    def __str__(self):
        return f'{self.project.key} - {self.name}'


class Version(TimeStampedUUIDModel, ProjectMixin, OrderedModel):
    """Project version/release."""

    name = models.CharField(_('name'), max_length=100)
    description = models.TextField(_('description'), blank=True)
    release_date = models.DateField(_('release date'), null=True, blank=True)
    released = models.BooleanField(_('released'), default=False)
    released_at = models.DateTimeField(_('released at'), null=True, blank=True)
    archived = models.BooleanField(_('archived'), default=False)

    class Meta:
        verbose_name = _('version')
        verbose_name_plural = _('versions')
        ordering = ['project', '-order', 'name']
        unique_together = [['name', 'project']]

    def __str__(self):
        return f'{self.project.key} - {self.name}'


class Label(TimeStampedUUIDModel, ProjectMixin):
    """Label for categorizing tasks."""

    name = models.CharField(_('name'), max_length=50)
    color = models.CharField(_('color'), max_length=7, default='#6366f1')
    description = models.TextField(_('description'), blank=True)

    class Meta:
        verbose_name = _('label')
        verbose_name_plural = _('labels')
        ordering = ['project', 'name']
        unique_together = [['name', 'project']]

    def __str__(self):
        return self.name


class Task(TimeStampedUUIDModel, SoftDeleteModel, OwnedModel, ProjectMixin, StatusModel, PriorityModel):
    """Task/Issue model."""

    class Type(models.TextChoices):
        EPIC = 'epic', _('Epic')
        STORY = 'story', _('Story')
        TASK = 'task', _('Task')
        BUG = 'bug', _('Bug')
        SUBTASK = 'subtask', _('Sub-task')
        SPIKE = 'spike', _('Spike')
        CHORE = 'chore', _('Chore')

    class Status(models.TextChoices):
        BACKLOG = 'backlog', _('Backlog')
        TODO = 'todo', _('To Do')
        READY = 'ready', _('Ready')
        IN_PROGRESS = 'in_progress', _('In Progress')
        IN_REVIEW = 'in_review', _('In Review')
        TESTING = 'testing', _('Testing')
        DONE = 'done', _('Done')
        CLOSED = 'closed', _('Closed')
        CANCELLED = 'cancelled', _('Cancelled')
        BLOCKED = 'blocked', _('Blocked')

    # Identification
    project = models.ForeignKey(
        Project,
        on_delete=models.CASCADE,
        related_name='tasks',
    )
    key = models.CharField(_('key'), max_length=20, db_index=True)  # e.g., PROJ-123
    number = models.PositiveIntegerField(_('number'), db_index=True)  # Sequential number

    # Details
    title = models.CharField(_('title'), max_length=500)
    description = models.TextField(_('description'), blank=True)
    task_type = models.ForeignKey(
        TaskType,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='tasks',
    )

    # Hierarchy
    parent = models.ForeignKey(
        'self',
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='subtasks',
    )
    epic = models.ForeignKey(
        'self',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='epic_tasks',
        limit_choices_to={'task_type__category': TaskType.Category.EPIC},
    )

    # Assignment
    assignee = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='assigned_tasks',
    )
    reporter = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='reported_tasks',
    )

    # Sprint & Planning
    sprint = models.ForeignKey(
        'agile.Sprint',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='tasks',
    )
    story_points = models.DecimalField(_('story points'), max_digits=5, decimal_places=1, null=True, blank=True)
    original_estimate = models.DurationField(_('original estimate'), null=True, blank=True)
    remaining_estimate = models.DurationField(_('remaining estimate'), null=True, blank=True)
    time_spent = models.DurationField(_('time spent'), default=timezone.timedelta)

    # Dates
    due_date = models.DateTimeField(_('due date'), null=True, blank=True)
    start_date = models.DateTimeField(_('start date'), null=True, blank=True)
    completed_at = models.DateTimeField(_('completed at'), null=True, blank=True)

    # Status workflow
    status = models.CharField(
        _('status'),
        max_length=20,
        choices=Status.choices,
        default=Status.BACKLOG,
        db_index=True,
    )
    workflow_status = models.ForeignKey(
        WorkflowStatus,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='tasks',
    )

    # Relations
    components = models.ManyToManyField(Component, related_name='tasks', blank=True)
    versions = models.ManyToManyField(Version, related_name='tasks', blank=True)
    labels = TaggableManager(through='TaskLabel', blank=True)
    fix_versions = models.ManyToManyField(Version, related_name='fixed_tasks', blank=True)

    # Dependencies
    blockers = models.ManyToManyField(
        'self',
        symmetrical=False,
        related_name='blocked_by',
        blank=True,
    )
    duplicates = models.ManyToManyField(
        'self',
        symmetrical=False,
        related_name='duplicated_by',
        blank=True,
    )
    relates_to = models.ManyToManyField(
        'self',
        symmetrical=True,
        related_name='related_to',
        blank=True,
    )

    # Custom fields
    custom_fields = models.JSONField(_('custom fields'), default=dict, blank=True)

    # Git integration
    github_issue_number = models.PositiveIntegerField(_('GitHub issue #'), null=True, blank=True)
    gitlab_issue_iid = models.PositiveIntegerField(_('GitLab issue IID'), null=True, blank=True)
    jira_issue_key = models.CharField(_('Jira issue key'), max_length=50, blank=True)

    history = HistoricalRecords()

    class Meta:
        verbose_name = _('task')
        verbose_name_plural = _('tasks')
        ordering = ['project', '-priority', 'status', 'number']
        indexes = [
            models.Index(fields=['project', 'number']),
            models.Index(fields=['project', 'status']),
            models.Index(fields=['project', 'assignee']),
            models.Index(fields=['project', 'sprint']),
            models.Index(fields=['project', 'epic']),
            models.Index(fields=['key']),
            models.Index(fields=['status']),
            models.Index(fields=['assignee']),
            models.Index(fields=['due_date']),
        ]
        constraints = [
            models.UniqueConstraint(fields=['project', 'number'], name='unique_task_number_per_project'),
        ]

    def __str__(self):
        return f'{self.key}: {self.title}'

    def save(self, *args, **kwargs):
        # Generate key and number
        if not self.number:
            self.number = self._get_next_number()
        if not self.key:
            self.key = f'{self.project.key}-{self.number}'

        # Set reporter on creation
        if not self.pk and not self.reporter:
            from core.utils import get_current_organization
            # Reporter would be set from request context
            pass

        # Update completed_at when status changes to done/closed
        if self.pk:
            old = Task.objects.get(pk=self.pk)
            if old.status != self.status and self.status in [self.Status.DONE, self.Status.CLOSED]:
                self.completed_at = timezone.now()
            elif old.status in [self.Status.DONE, self.Status.CLOSED] and self.status not in [self.Status.DONE, self.Status.CLOSED]:
                self.completed_at = None

        super().save(*args, **kwargs)

    def _get_next_number(self):
        from core.utils import get_next_order
        return get_next_order(Task, {'project': self.project})

    def get_absolute_url(self):
        from django.urls import reverse
        return reverse('projects:task_detail', kwargs={'project_pk': self.project.pk, 'pk': self.pk})

    @property
    def is_overdue(self):
        if self.due_date and self.status not in [self.Status.DONE, self.Status.CLOSED, self.Status.CANCELLED]:
            return self.due_date < timezone.now()
        return False

    @property
    def is_blocked(self):
        return self.blockers.filter(
            status__in=[self.Status.TODO, self.Status.IN_PROGRESS, self.Status.IN_REVIEW, self.Status.TESTING]
        ).exists()

    @property
    def subtask_count(self):
        return self.subtasks.filter(is_active=True).count()

    @property
    def completed_subtask_count(self):
        return self.subtasks.filter(status__in=[self.Status.DONE, self.Status.CLOSED], is_active=True).count()

    @property
    def subtask_progress(self):
        total = self.subtask_count
        if total == 0:
            return 0
        return round((self.completed_subtask_count / total) * 100, 1)


class TaskLabel(models.Model):
    """Through model for Task-Label relationship."""
    task = models.ForeignKey(Task, on_delete=models.CASCADE)
    label = models.ForeignKey(Label, on_delete=models.CASCADE)

    class Meta:
        unique_together = [['task', 'label']]


class Comment(TimeStampedUUIDModel, OwnedModel, ProjectMixin):
    """Comment on tasks, projects, etc."""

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

    class Meta:
        verbose_name = _('comment')
        verbose_name_plural = _('comments')
        ordering = ['created']
        indexes = [
            models.Index(fields=['content_type', 'object_id']),
            models.Index(fields=['created_by']),
        ]

    def __str__(self):
        return f'Comment by {self.created_by} on {self.content_type}#{self.object_id}'


class Attachment(TimeStampedUUIDModel, OwnedModel, ProjectMixin):
    """File attachment."""

    file = models.FileField(_('file'), upload_to='attachments/%Y/%m/')
    filename = models.CharField(_('filename'), max_length=255)
    file_size = models.PositiveIntegerField(_('file size'))
    mime_type = models.CharField(_('MIME type'), max_length=100)
    checksum = models.CharField(_('checksum'), max_length=64, blank=True)

    # Polymorphic relation
    content_type = models.ForeignKey(
        'contenttypes.ContentType',
        on_delete=models.CASCADE,
    )
    object_id = models.UUIDField(db_index=True)

    # Description
    description = models.TextField(_('description'), blank=True)

    class Meta:
        verbose_name = _('attachment')
        verbose_name_plural = _('attachments')
        ordering = ['-created']
        indexes = [
            models.Index(fields=['content_type', 'object_id']),
        ]

    def __str__(self):
        return self.filename

    def save(self, *args, **kwargs):
        if not self.filename:
            self.filename = self.file.name
        if not self.file_size:
            self.file_size = self.file.size
        if not self.checksum:
            from core.utils import get_file_hash
            self.checksum = get_file_hash(self.file)
        super().save(*args, **kwargs)


class TaskWatch(TimeStampedUUIDModel):
    """User watching a task."""

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='task_watches')
    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name='watchers')

    class Meta:
        unique_together = [['user', 'task']]

    def __str__(self):
        return f'{self.user} watching {self.task}'


class TaskVote(TimeStampedUUIDModel):
    """User voting on a task."""

    class Vote(models.IntegerChoices):
        UP = 1, _('Upvote')
        DOWN = -1, _('Downvote')

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='task_votes')
    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name='votes')
    vote = models.IntegerField(_('vote'), choices=Vote.choices)

    class Meta:
        unique_together = [['user', 'task']]

    def __str__(self):
        return f'{self.user} {self.get_vote_display()} {self.task}'


# Import at bottom to avoid circular imports
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType