"""
Models for Tasks and Task Management.
"""
from django.db import models
from django.conf import settings
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from django.urls import reverse
from teams.models import User
from projects.models import Project, Milestone


class TaskQuerySet(models.QuerySet):
    """Custom queryset for Task model."""
    
    def active(self):
        return self.exclude(status__in=['done', 'cancelled'])
    
    def for_user(self, user):
        """Get tasks accessible to user."""
        if user.is_superuser:
            return self
        return self.filter(
            models.Q(project__owner=user) |
            models.Q(project__members__user=user, project__members__is_active=True) |
            models.Q(assignee=user) |
            models.Q(created_by=user)
        ).distinct()
    
    def with_relations(self):
        return self.select_related(
            'project', 'assignee', 'created_by', 'milestone', 'parent'
        ).prefetch_related(
            'tags', 'subtasks', 'comments__author', 'attachments'
        )


class TaskManager(models.Manager.from_queryset(TaskQuerySet)):
    pass


class Tag(models.Model):
    """
    Task tags/labels.
    """
    project = models.ForeignKey(
        Project,
        on_delete=models.CASCADE,
        related_name='tags'
    )
    name = models.CharField(max_length=50)
    color = models.CharField(max_length=7, default='#6b7280')
    description = models.TextField(blank=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        db_table = 'tags'
        unique_together = ['project', 'name']
        verbose_name = _('Tag')
        verbose_name_plural = _('Tags')
        ordering = ['name']
    
    def __str__(self):
        return self.name


class Task(models.Model):
    """
    Main task model with full project management features.
    """
    STATUS_CHOICES = [
        ('backlog', 'Backlog'),
        ('todo', 'To Do'),
        ('in_progress', 'In Progress'),
        ('in_review', 'In Review'),
        ('done', 'Done'),
        ('cancelled', 'Cancelled'),
    ]
    
    PRIORITY_CHOICES = [
        ('low', 'Low'),
        ('medium', 'Medium'),
        ('high', 'High'),
        ('critical', 'Critical'),
    ]
    
    TYPE_CHOICES = [
        ('task', 'Task'),
        ('bug', 'Bug'),
        ('feature', 'Feature'),
        ('story', 'Story'),
        ('epic', 'Epic'),
        ('subtask', 'Subtask'),
    ]
    
    # Basic info
    project = models.ForeignKey(
        Project,
        on_delete=models.CASCADE,
        related_name='tasks'
    )
    title = models.CharField(max_length=500)
    description = models.TextField(blank=True)
    task_type = models.CharField(max_length=20, choices=TYPE_CHOICES, default='task')
    
    # Identification
    task_number = models.PositiveIntegerField()
    # Composite key: project.key-task_number (e.g., PROJ-123)
    
    # Status & Priority
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='backlog')
    priority = models.CharField(max_length=10, choices=PRIORITY_CHOICES, default='medium')
    
    # Assignment
    assignee = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='assigned_tasks'
    )
    created_by = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        related_name='created_tasks'
    )
    
    # Hierarchy
    parent = models.ForeignKey(
        'self',
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='subtasks'
    )
    milestone = models.ForeignKey(
        Milestone,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='tasks'
    )
    
    # Kanban
    board = models.ForeignKey(
        'KanbanBoard',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='tasks'
    )
    column = models.ForeignKey(
        'KanbanColumn',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='tasks'
    )
    position = models.PositiveIntegerField(default=0)
    
    # Dates
    start_date = models.DateField(null=True, blank=True)
    due_date = models.DateField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    
    # Time tracking
    estimated_hours = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    logged_hours = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    remaining_hours = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    
    # Progress
    progress = models.PositiveIntegerField(default=0, help_text="Progress percentage 0-100")
    
    # Tags
    tags = models.ManyToManyField(Tag, blank=True, related_name='tasks')
    
    # 3D Visualization
    position_3d = models.JSONField(default=dict, blank=True)
    color_3d = models.CharField(max_length=7, blank=True)
    
    # Settings
    is_blocked = models.BooleanField(default=False)
    block_reason = models.TextField(blank=True)
    is_recurring = models.BooleanField(default=False)
    recurrence_rule = models.JSONField(default=dict, blank=True)
    
    # Metadata
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    objects = TaskManager()
    
    class Meta:
        db_table = 'tasks'
        verbose_name = _('Task')
        verbose_name_plural = _('Tasks')
        ordering = ['project', 'position', '-priority', 'due_date']
        unique_together = ['project', 'task_number']
        indexes = [
            models.Index(fields=['project', 'status']),
            models.Index(fields=['assignee', 'status']),
            models.Index(fields=['project', 'milestone']),
            models.Index(fields=['board', 'column', 'position']),
            models.Index(fields=['due_date', 'status']),
        ]
    
    def __str__(self):
        return f"{self.project.key}-{self.task_number}: {self.title}"
    
    def get_absolute_url(self):
        return reverse('tasks:detail', kwargs={'project_pk': self.project.pk, 'pk': self.pk})
    
    @property
    def task_key(self):
        return f"{self.project.key}-{self.task_number}"
    
    @property
    def is_overdue(self):
        if self.due_date and self.status not in ['done', 'cancelled']:
            return timezone.now().date() > self.due_date
        return False
    
    @property
    def days_until_due(self):
        if self.due_date:
            delta = self.due_date - timezone.now().date()
            return delta.days
        return None
    
    @property
    def subtask_count(self):
        return self.subtasks.count()
    
    @property
    def completed_subtask_count(self):
        return self.subtasks.filter(status='done').count()
    
    @property
    def subtask_progress(self):
        total = self.subtask_count
        if total == 0:
            return 100 if self.status == 'done' else 0
        return round((self.completed_subtask_count / total) * 100)
    
    @property
    def time_spent_percentage(self):
        if self.estimated_hours and self.estimated_hours > 0:
            return round((float(self.logged_hours) / float(self.estimated_hours)) * 100, 1)
        return 0
    
    def save(self, *args, **kwargs):
        # Auto-generate task number
        if not self.task_number:
            last_task = Task.objects.filter(project=self.project).order_by('-task_number').first()
            self.task_number = (last_task.task_number + 1) if last_task else 1
        
        # Update completion status
        if self.status == 'done' and not self.completed_at:
            self.completed_at = timezone.now()
            self.progress = 100
        elif self.status != 'done' and self.completed_at:
            self.completed_at = None
        
        # Update remaining hours
        if self.estimated_hours and self.logged_hours is not None:
            self.remaining_hours = max(0, self.estimated_hours - self.logged_hours)
        
        super().save(*args, **kwargs)


class TaskComment(models.Model):
    """
    Task comments/discussion.
    """
    task = models.ForeignKey(
        Task,
        on_delete=models.CASCADE,
        related_name='comments'
    )
    author = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        related_name='task_comments'
    )
    content = models.TextField()
    
    # Threading
    parent = models.ForeignKey(
        'self',
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='replies'
    )
    
    # Mentions
    mentions = models.ManyToManyField(
        User,
        blank=True,
        related_name='mentioned_in_comments'
    )
    
    # Metadata
    is_system = models.BooleanField(default=False)
    metadata = models.JSONField(default=dict, blank=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'task_comments'
        verbose_name = _('Task Comment')
        verbose_name_plural = _('Task Comments')
        ordering = ['created_at']
    
    def __str__(self):
        return f"Comment by {self.author} on {self.task}"
    
    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        # Extract mentions from content
        import re
        mentioned_usernames = re.findall(r'@(\w+)', self.content)
        if mentioned_usernames:
            mentioned_users = User.objects.filter(username__in=mentioned_usernames)
            self.mentions.set(mentioned_users)


class TaskAttachment(models.Model):
    """
    Task file attachments.
    """
    task = models.ForeignKey(
        Task,
        on_delete=models.CASCADE,
        related_name='attachments'
    )
    file = models.FileField(upload_to='task_attachments/%Y/%m/')
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    uploaded_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        related_name='uploaded_task_attachments'
    )
    file_size = models.PositiveIntegerField()
    mime_type = models.CharField(max_length=100)
    
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        db_table = 'task_attachments'
        verbose_name = _('Task Attachment')
        verbose_name_plural = _('Task Attachments')
        ordering = ['-created_at']
    
    def __str__(self):
        return self.name
    
    def save(self, *args, **kwargs):
        if self.file and not self.file_size:
            self.file_size = self.file.size
        if self.file and not self.mime_type:
            import mimetypes
            self.mime_type = mimetypes.guess_type(self.file.name)[0] or 'application/octet-stream'
        if not self.name and self.file:
            self.name = self.file.name
        super().save(*args, **kwargs)


class TimeEntry(models.Model):
    """
    Time tracking entries for tasks.
    """
    task = models.ForeignKey(
        Task,
        on_delete=models.CASCADE,
        related_name='time_entries'
    )
    user = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        related_name='time_entries'
    )
    date = models.DateField()
    hours = models.DecimalField(max_digits=5, decimal_places=2)
    description = models.TextField(blank=True)
    
    # Billing
    is_billable = models.BooleanField(default=True)
    hourly_rate = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'time_entries'
        verbose_name = _('Time Entry')
        verbose_name_plural = _('Time Entries')
        ordering = ['-date', '-created_at']
        indexes = [
            models.Index(fields=['task', 'date']),
            models.Index(fields=['user', 'date']),
        ]
    
    def __str__(self):
        return f"{self.user} - {self.task} - {self.hours}h on {self.date}"


class KanbanBoard(models.Model):
    """
    Kanban board for project.
    """
    project = models.ForeignKey(
        Project,
        on_delete=models.CASCADE,
        related_name='kanban_boards'
    )
    name = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    is_default = models.BooleanField(default=False)
    
    # Settings
    show_task_numbers = models.BooleanField(default=True)
    show_assignee_avatars = models.BooleanField(default=True)
    show_priority = models.BooleanField(default=True)
    show_tags = models.BooleanField(default=True)
    show_due_dates = models.BooleanField(default=True)
    show_time_tracking = models.BooleanField(default=True)
    
    # 3D View
    enable_3d_view = models.BooleanField(default=False)
    camera_position = models.JSONField(default=dict, blank=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'kanban_boards'
        verbose_name = _('Kanban Board')
        verbose_name_plural = _('Kanban Boards')
        ordering = ['-is_default', 'name']
    
    def __str__(self):
        return f"{self.project} - {self.name}"
    
    def get_absolute_url(self):
        return reverse('tasks:board', kwargs={'project_pk': self.project.pk, 'board_pk': self.pk})


class KanbanColumn(models.Model):
    """
    Kanban board columns.
    """
    board = models.ForeignKey(
        KanbanBoard,
        on_delete=models.CASCADE,
        related_name='columns'
    )
    name = models.CharField(max_length=100)
    order = models.PositiveIntegerField(default=0)
    color = models.CharField(max_length=7, default='#6b7280')
    
    # Status mapping
    status = models.CharField(max_length=20, choices=Task.STATUS_CHOICES)
    
    # Limits
    wip_limit = models.PositiveIntegerField(null=True, blank=True, help_text="Work in progress limit")
    
    # Settings
    is_collapsed = models.BooleanField(default=False)
    auto_assign = models.BooleanField(default=False)
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'kanban_columns'
        verbose_name = _('Kanban Column')
        verbose_name_plural = _('Kanban Columns')
        ordering = ['board', 'order']
        unique_together = ['board', 'order']
    
    def __str__(self):
        return f"{self.board} - {self.name}"
    
    @property
    def task_count(self):
        return self.tasks.count()
    
    @property
    def is_wip_exceeded(self):
        if self.wip_limit:
            return self.task_count >= self.wip_limit
        return False


class TaskDependency(models.Model):
    """
    Task dependencies (blocking relationships).
    """
    DEPENDENCY_TYPES = [
        ('blocks', 'Blocks'),
        ('is_blocked_by', 'Is Blocked By'),
        ('relates_to', 'Relates To'),
        ('duplicates', 'Duplicates'),
        ('is_duplicated_by', 'Is Duplicated By'),
    ]
    
    from_task = models.ForeignKey(
        Task,
        on_delete=models.CASCADE,
        related_name='dependencies'
    )
    to_task = models.ForeignKey(
        Task,
        on_delete=models.CASCADE,
        related_name='dependents'
    )
    dependency_type = models.CharField(max_length=20, choices=DEPENDENCY_TYPES, default='blocks')
    
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        related_name='created_dependencies'
    )
    
    class Meta:
        db_table = 'task_dependencies'
        unique_together = ['from_task', 'to_task', 'dependency_type']
        verbose_name = _('Task Dependency')
        verbose_name_plural = _('Task Dependencies')
    
    def __str__(self):
        return f"{self.from_task} {self.get_dependency_type_display()} {self.to_task}"
    
    def clean(self):
        from django.core.exceptions import ValidationError
        if self.from_task == self.to_task:
            raise ValidationError("A task cannot depend on itself.")
        # Check for circular dependencies
        if self._would_create_cycle():
            raise ValidationError("This dependency would create a circular reference.")
    
    def _would_create_cycle(self):
        """Check if adding this dependency creates a cycle."""
        visited = set()
        stack = [self.to_task]
        while stack:
            task = stack.pop()
            if task.id == self.from_task.id:
                return True
            if task.id in visited:
                continue
            visited.add(task.id)
            # Get tasks that this task blocks
            blocked = TaskDependency.objects.filter(
                from_task=task,
                dependency_type='blocks'
            ).values_list('to_task_id', flat=True)
            stack.extend(blocked)
        return False