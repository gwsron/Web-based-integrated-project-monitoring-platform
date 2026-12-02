"""
Agile models for Project Monitoring Platform.
Sprint, Board, Column, Backlog, Epic, Roadmap, etc.
"""
import uuid
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from django.conf import settings
from model_utils.models import TimeStampedModel
from simple_history.models import HistoricalRecords
from mptt.models import MPTTModel, TreeForeignKey
from core.models import (
    UUIDModel, TimeStampedUUIDModel, SoftDeleteModel, OwnedModel,
    ProjectMixin, OrderedModel, NamedModel, NamedUUIDModel,
    BaseModel, ProjectBaseModel
)
from projects.models import Project, Task
from accounts.models import User


class Sprint(TimeStampedUUIDModel, SoftDeleteModel, OwnedModel, ProjectMixin, StatusModel):
    """Sprint/Iteration model."""

    class Status(models.TextChoices):
        PLANNED = 'planned', _('Planned')
        ACTIVE = 'active', _('Active')
        COMPLETED = 'completed', _('Completed')
        CLOSED = 'closed', _('Closed')

    name = models.CharField(_('name'), max_length=255)
    goal = models.TextField(_('goal'), blank=True)

    # Dates
    start_date = models.DateField(_('start date'))
    end_date = models.DateField(_('end date'))

    # Status
    status = models.CharField(
        _('status'),
        max_length=20,
        choices=Status.choices,
        default=Status.PLANNED,
        db_index=True,
    )

    # Capacity
    capacity_hours = models.DecimalField(_('capacity (hours)'), max_digits=6, decimal_places=1, default=0)
    velocity_points = models.DecimalField(_('velocity (points)'), max_digits=6, decimal_places=1, default=0)

    # Completion
    completed_at = models.DateTimeField(_('completed at'), null=True, blank=True)
    completed_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='completed_sprints',
    )

    # Retrospective
    retrospective = models.TextField(_('retrospective'), blank=True)
    retrospective_date = models.DateTimeField(_('retrospective date'), null=True, blank=True)

    history = HistoricalRecords()

    class Meta:
        verbose_name = _('sprint')
        verbose_name_plural = _('sprints')
        ordering = ['project', '-start_date']
        indexes = [
            models.Index(fields=['project', 'status']),
            models.Index(fields=['project', 'start_date', 'end_date']),
        ]
        constraints = [
            models.UniqueConstraint(fields=['project', 'name'], name='unique_sprint_name_per_project'),
        ]

    def __str__(self):
        return f'{self.project.key} - {self.name}'

    def save(self, *args, **kwargs):
        # Update status based on dates
        today = timezone.now().date()
        if self.status == self.Status.PLANNED and self.start_date <= today:
            self.status = self.Status.ACTIVE
        elif self.status == self.Status.ACTIVE and self.end_date < today:
            self.status = self.Status.COMPLETED

        # Set completed_at when completing
        if self.pk:
            old = Sprint.objects.get(pk=self.pk)
            if old.status != self.status and self.status == self.Status.COMPLETED:
                self.completed_at = timezone.now()
                self.completed_by = self.updated_by

        super().save(*args, **kwargs)

    @property
    def is_active(self):
        return self.status == self.Status.ACTIVE

    @property
    def is_overdue(self):
        return self.status == self.Status.ACTIVE and self.end_date < timezone.now().date()

    @property
    def days_remaining(self):
        if self.status == self.Status.ACTIVE:
            return (self.end_date - timezone.now().date()).days
        return None

    @property
    def progress(self):
        """Calculate sprint progress based on completed story points."""
        tasks = self.tasks.filter(is_active=True)
        total_points = tasks.aggregate(total=models.Sum('story_points'))['total'] or 0
        if total_points == 0:
            return 0
        completed_points = tasks.filter(
            status__in=[Task.Status.DONE, Task.Status.CLOSED]
        ).aggregate(total=models.Sum('story_points'))['total'] or 0
        return round((completed_points / total_points) * 100, 1)

    @property
    def task_count(self):
        return self.tasks.filter(is_active=True).count()

    @property
    def completed_task_count(self):
        return self.tasks.filter(status__in=[Task.Status.DONE, Task.Status.CLOSED], is_active=True).count()


class Board(TimeStampedUUIDModel, SoftDeleteModel, OwnedModel, ProjectMixin):
    """Kanban/Scrum board."""

    class Type(models.TextChoices):
        KANBAN = 'kanban', _('Kanban')
        SCRUM = 'scrum', _('Scrum')

    name = models.CharField(_('name'), max_length=255)
    description = models.TextField(_('description'), blank=True)
    board_type = models.CharField(_('type'), max_length=20, choices=Type.choices, default=Type.KANBAN)

    # Filter
    filter_query = models.JSONField(_('filter query'), default=dict, blank=True)
    quick_filters = models.JSONField(_('quick filters'), default=list, blank=True)

    # Settings
    show_estimates = models.BooleanField(_('show estimates'), default=True)
    show_assignee = models.BooleanField(_('show assignee'), default=True)
    show_priority = models.BooleanField(_('show priority'), default=True)
    show_labels = models.BooleanField(_('show labels'), default=True)
    card_cover_images = models.BooleanField(_('card cover images'), default=False)

    # Defaults
    is_default = models.BooleanField(_('default'), default=False)

    history = HistoricalRecords()

    class Meta:
        verbose_name = _('board')
        verbose_name_plural = _('boards')
        ordering = ['project', 'name']
        indexes = [
            models.Index(fields=['project', 'is_default']),
        ]

    def __str__(self):
        return f'{self.project.key} - {self.name}'


class Column(TimeStampedUUIDModel, OwnedModel):
    """Board column."""

    board = models.ForeignKey(
        Board,
        on_delete=models.CASCADE,
        related_name='columns',
    )
    name = models.CharField(_('name'), max_length=100)
    description = models.TextField(_('description'), blank=True)

    # Status mapping
    statuses = models.JSONField(_('statuses'), default=list, help_text='List of status keys mapped to this column')

    # WIP Limits
    wip_limit = models.PositiveIntegerField(_('WIP limit'), null=True, blank=True)
    wip_limit_enabled = models.BooleanField(_('WIP limit enabled'), default=False)

    # Appearance
    color = models.CharField(_('color'), max_length=7, default='#6366f1')
    min_width = models.PositiveIntegerField(_('min width (px)'), default=250)

    # Behavior
    is_done_column = models.BooleanField(_('done column'), default=False)

    class Meta:
        verbose_name = _('column')
        verbose_name_plural = _('columns')
        ordering = ['board', 'order']

    def __str__(self):
        return f'{self.board.name} - {self.name}'

    @property
    def card_count(self):
        return self.cards.filter(is_active=True).count()

    @property
    def is_wip_exceeded(self):
        if self.wip_limit_enabled and self.wip_limit:
            return self.card_count > self.wip_limit
        return False


class Card(TimeStampedUUIDModel, SoftDeleteModel, OwnedModel, ProjectMixin, PriorityModel):
    """Card on a board (represents a task)."""

    board = models.ForeignKey(
        Board,
        on_delete=models.CASCADE,
        related_name='cards',
    )
    column = models.ForeignKey(
        Column,
        on_delete=models.CASCADE,
        related_name='cards',
    )
    task = models.OneToOneField(
        Task,
        on_delete=models.CASCADE,
        related_name='board_card',
    )

    # Position within column
    position = models.PositiveIntegerField(_('position'), default=0)

    # Card customization
    cover_image = models.ImageField(_('cover image'), upload_to='card_covers/', blank=True, null=True)
    cover_color = models.CharField(_('cover color'), max_length=7, blank=True)

    history = HistoricalRecords()

    class Meta:
        verbose_name = _('card')
        verbose_name_plural = _('cards')
        ordering = ['board', 'column', 'position']
        indexes = [
            models.Index(fields=['board', 'column', 'position']),
            models.Index(fields=['task']),
        ]

    def __str__(self):
        return f'{self.board.name} - {self.task.key}'


class Swimlane(TimeStampedUUIDModel, OwnedModel):
    """Swimlane on a board."""

    class Type(models.TextChoices):
        ASSIGNEE = 'assignee', _('Assignee')
        EPIC = 'epic', _('Epic')
        COMPONENT = 'component', _('Component')
        PRIORITY = 'priority', _('Priority')
        LABEL = 'label', _('Label')
        CUSTOM = 'custom', _('Custom')

    board = models.ForeignKey(
        Board,
        on_delete=models.CASCADE,
        related_name='swimlanes',
    )
    name = models.CharField(_('name'), max_length=100)
    swimlane_type = models.CharField(_('type'), max_length=20, choices=Type.choices, default=Type.CUSTOM)
    filter_query = models.JSONField(_('filter query'), default=dict, blank=True)

    class Meta:
        verbose_name = _('swimlane')
        verbose_name_plural = _('swimlanes')
        ordering = ['board', 'order']

    def __str__(self):
        return f'{self.board.name} - {self.name}'


class Backlog(TimeStampedUUIDModel, ProjectMixin):
    """Product backlog."""

    project = models.OneToOneField(
        Project,
        on_delete=models.CASCADE,
        related_name='backlog',
    )

    class Meta:
        verbose_name = _('backlog')
        verbose_name_plural = _('backlogs')

    def __str__(self):
        return f'Backlog: {self.project.name}'


class BacklogItem(TimeStampedUUIDModel, OwnedModel, ProjectMixin, PriorityModel, OrderedModel):
    """Item in the backlog."""

    backlog = models.ForeignKey(
        Backlog,
        on_delete=models.CASCADE,
        related_name='items',
    )
    task = models.OneToOneField(
        Task,
        on_delete=models.CASCADE,
        related_name='backlog_item',
    )

    # Ranking (for drag-drop ordering)
    rank = models.DecimalField(_('rank'), max_digits=20, decimal_places=10, default=0)

    class Meta:
        verbose_name = _('backlog item')
        verbose_name_plural = _('backlog items')
        ordering = ['backlog', 'rank']
        indexes = [
            models.Index(fields=['backlog', 'rank']),
        ]

    def __str__(self):
        return f'{self.backlog.project.key} - {self.task.key}'


class Epic(TimeStampedUUIDModel, SoftDeleteModel, OwnedModel, ProjectMixin, StatusModel, PriorityModel):
    """Epic (large body of work)."""

    class Status(models.TextChoices):
        DRAFT = 'draft', _('Draft')
        PLANNING = 'planning', _('Planning')
        IN_PROGRESS = 'in_progress', _('In Progress')
        ON_HOLD = 'on_hold', _('On Hold')
        DONE = 'done', _('Done')
        CANCELLED = 'cancelled', _('Cancelled')

    name = models.CharField(_('name'), max_length=255)
    description = models.TextField(_('description'), blank=True)
    color = models.CharField(_('color'), max_length=7, default='#8b5cf6')

    # Progress
    progress = models.DecimalField(_('progress'), max_digits=5, decimal_places=2, default=0)

    # Dates
    target_start = models.DateField(_('target start'), null=True, blank=True)
    target_end = models.DateField(_('target end'), null=True, blank=True)
    actual_start = models.DateField(_('actual start'), null=True, blank=True)
    actual_end = models.DateField(_('actual end'), null=True, blank=True)

    # Owner
    owner = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='owned_epics',
    )

    history = HistoricalRecords()

    class Meta:
        verbose_name = _('epic')
        verbose_name_plural = _('epics')
        ordering = ['project', '-priority', 'name']
        indexes = [
            models.Index(fields=['project', 'status']),
            models.Index(fields=['project', 'owner']),
        ]

    def __str__(self):
        return f'{self.project.key} - {self.name}'

    def update_progress(self):
        """Update epic progress based on child tasks."""
        from django.db.models import Count, Q
        from projects.models import Task

        tasks = Task.objects.filter(epic=self, is_active=True)
        total = tasks.count()
        if total == 0:
            self.progress = 0
        else:
            completed = tasks.filter(status__in=[Task.Status.DONE, Task.Status.CLOSED]).count()
            self.progress = round((completed / total) * 100, 2)
        self.save(update_fields=['progress', 'modified'])


class Roadmap(TimeStampedUUIDModel, ProjectMixin):
    """Project roadmap."""

    name = models.CharField(_('name'), max_length=255)
    description = models.TextField(_('description'), blank=True)
    start_date = models.DateField(_('start date'))
    end_date = models.DateField(_('end date'))
    is_default = models.BooleanField(_('default'), default=False)

    class Meta:
        verbose_name = _('roadmap')
        verbose_name_plural = _('roadmaps')
        ordering = ['project', 'name']

    def __str__(self):
        return f'{self.project.key} - {self.name}'


class RoadmapItem(TimeStampedUUIDModel, OwnedModel, ProjectMixin):
    """Item on a roadmap."""

    roadmap = models.ForeignKey(
        Roadmap,
        on_delete=models.CASCADE,
        related_name='items',
    )
    epic = models.ForeignKey(
        Epic,
        on_delete=models.CASCADE,
        related_name='roadmap_items',
    )

    # Timeline
    start_date = models.DateField(_('start date'))
    end_date = models.DateField(_('end date'))

    # Progress
    progress = models.DecimalField(_('progress'), max_digits=5, decimal_places=2, default=0)

    class Meta:
        verbose_name = _('roadmap item')
        verbose_name_plural = _('roadmap items')
        ordering = ['roadmap', 'start_date']

    def __str__(self):
        return f'{self.roadmap.name} - {self.epic.name}'


class VelocityRecord(TimeStampedModel):
    """Velocity tracking for sprints."""

    sprint = models.OneToOneField(
        Sprint,
        on_delete=models.CASCADE,
        related_name='velocity_record',
    )
    committed_points = models.DecimalField(_('committed points'), max_digits=6, decimal_places=1, default=0)
    completed_points = models.DecimalField(_('completed points'), max_digits=6, decimal_places=1, default=0)
    carried_over_points = models.DecimalField(_('carried over points'), max_digits=6, decimal_places=1, default=0)

    # Breakdown
    points_by_type = models.JSONField(_('points by type'), default=dict)
    points_by_assignee = models.JSONField(_('points by assignee'), default=dict)

    class Meta:
        verbose_name = _('velocity record')
        verbose_name_plural = _('velocity records')

    def __str__(self):
        return f'Velocity: {self.sprint.name} ({self.completed_points} pts)'

    @property
    def velocity(self):
        return self.completed_points


class BurndownDataPoint(TimeStampedModel):
    """Daily burndown data point."""

    sprint = models.ForeignKey(
        Sprint,
        on_delete=models.CASCADE,
        related_name='burndown_data',
    )
    date = models.DateField(_('date'))
    remaining_points = models.DecimalField(_('remaining points'), max_digits=6, decimal_places=1, default=0)
    ideal_remaining = models.DecimalField(_('ideal remaining'), max_digits=6, decimal_places=1, default=0)

    class Meta:
        verbose_name = _('burndown data point')
        verbose_name_plural = _('burndown data points')
        unique_together = [['sprint', 'date']]
        ordering = ['sprint', 'date']

    def __str__(self):
        return f'Burndown: {self.sprint.name} - {self.date}'


class CumulativeFlowDataPoint(TimeStampedModel):
    """Cumulative flow data point."""

    board = models.ForeignKey(
        Board,
        on_delete=models.CASCADE,
        related_name='cumulative_flow_data',
    )
    date = models.DateField(_('date'))
    column_data = models.JSONField(_('column data'), default=dict)  # {column_id: count}

    class Meta:
        verbose_name = _('cumulative flow data point')
        verbose_name_plural = _('cumulative flow data points')
        unique_together = [['board', 'date']]
        ordering = ['board', 'date']

    def __str__(self):
        return f'CFD: {self.board.name} - {self.date}'