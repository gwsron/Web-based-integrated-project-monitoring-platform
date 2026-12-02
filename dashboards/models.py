"""
Dashboard models for Project Monitoring Platform.
Dashboard, Widget, Report, Chart, etc.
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
    ProjectMixin, OrderedModel, NamedModel, NamedUUIDModel,
    BaseModel, ProjectBaseModel, OrganizationMixin
)
from projects.models import Project
from accounts.models import User, Organization


class Dashboard(TimeStampedUUIDModel, SoftDeleteModel, OwnedModel, ProjectMixin):
    """Dashboard model."""

    class Type(models.TextChoices):
        PERSONAL = 'personal', _('Personal')
        PROJECT = 'project', _('Project')
        PORTFOLIO = 'portfolio', _('Portfolio')
        TEAM = 'team', _('Team')
        EXECUTIVE = 'executive', _('Executive')

    name = models.CharField(_('name'), max_length=255)
    description = models.TextField(_('description'), blank=True)
    dashboard_type = models.CharField(_('type'), max_length=20, choices=Type.choices, default=Type.PERSONAL)

    # Layout
    layout = models.JSONField(_('layout'), default=dict, help_text='Grid layout configuration')
    columns = models.PositiveIntegerField(_('columns'), default=12)
    row_height = models.PositiveIntegerField(_('row height (px)'), default=100)

    # Sharing
    is_public = models.BooleanField(_('public'), default=False)
    shared_with = models.ManyToManyField(User, related_name='shared_dashboards', blank=True)
    shared_with_teams = models.ManyToManyField('accounts.Team', related_name='shared_dashboards', blank=True)

    # Default
    is_default = models.BooleanField(_('default'), default=False)

    history = HistoricalRecords()

    class Meta:
        verbose_name = _('dashboard')
        verbose_name_plural = _('dashboards')
        ordering = ['project', 'name']
        indexes = [
            models.Index(fields=['project', 'dashboard_type']),
            models.Index(fields=['owner', 'dashboard_type']),
        ]

    def __str__(self):
        return f'{self.project.key if self.project else "Global"} - {self.name}'


class Widget(TimeStampedUUIDModel, OwnedModel, ProjectMixin):
    """Dashboard widget."""

    class Type(models.TextChoices):
        # Charts
        LINE_CHART = 'line_chart', _('Line Chart')
        BAR_CHART = 'bar_chart', _('Bar Chart')
        PIE_CHART = 'pie_chart', _('Pie Chart')
        DONUT_CHART = 'donut_chart', _('Donut Chart')
        AREA_CHART = 'area_chart', _('Area Chart')
        SCATTER_CHART = 'scatter_chart', _('Scatter Chart')
        HEATMAP = 'heatmap', _('Heatmap')

        # Metrics
        METRIC = 'metric', _('Metric')
        KPI = 'kpi', _('KPI')
        PROGRESS_BAR = 'progress_bar', _('Progress Bar')
        GAUGE = 'gauge', _('Gauge')

        # Tables
        TABLE = 'table', _('Table')
        PIVOT_TABLE = 'pivot_table', _('Pivot Table')
        TASK_LIST = 'task_list', _('Task List')
        SPRINT_LIST = 'sprint_list', _('Sprint List')

        # Agile
        BURNDOWN = 'burndown', _('Burndown Chart')
        VELOCITY = 'velocity', _('Velocity Chart')
        CUMULATIVE_FLOW = 'cumulative_flow', _('Cumulative Flow Diagram')
        CONTROL_CHART = 'control_chart', _('Control Chart')

        # Project
        PROJECT_HEALTH = 'project_health', _('Project Health')
        TEAM_CAPACITY = 'team_capacity', _('Team Capacity')
        BUDGET_BURN = 'budget_burn', _('Budget Burn')
        RISK_MATRIX = 'risk_matrix', _('Risk Matrix')

        # Text
        MARKDOWN = 'markdown', _('Markdown')
        RICH_TEXT = 'rich_text', _('Rich Text')
        IFRAME = 'iframe', _('Iframe')

    dashboard = models.ForeignKey(
        Dashboard,
        on_delete=models.CASCADE,
        related_name='widgets',
    )
    widget_type = models.CharField(_('type'), max_length=30, choices=Type.choices)
    title = models.CharField(_('title'), max_length=255)
    description = models.TextField(_('description'), blank=True)

    # Data source configuration
    data_source = models.CharField(_('data source'), max_length=50, blank=True)  # e.g., 'tasks', 'sprints', 'finance'
    query_config = models.JSONField(_('query config'), default=dict, help_text='Filter, group by, aggregation config')
    visualization_config = models.JSONField(_('visualization config'), default=dict, help_text='Chart options, colors, etc.')

    # Position & Size
    x = models.PositiveIntegerField(_('x'), default=0)
    y = models.PositiveIntegerField(_('y'), default=0)
    width = models.PositiveIntegerField(_('width'), default=4)
    height = models.PositiveIntegerField(_('height'), default=3)
    min_width = models.PositiveIntegerField(_('min width'), default=2)
    min_height = models.PositiveIntegerField(_('min height'), default=2)

    # Refresh
    auto_refresh = models.BooleanField(_('auto refresh'), default=False)
    refresh_interval = models.PositiveIntegerField(_('refresh interval (seconds)'), default=300)

    # Caching
    cached_data = models.JSONField(_('cached data'), default=dict, blank=True)
    cached_at = models.DateTimeField(_('cached at'), null=True, blank=True)

    # Permissions
    required_permissions = models.JSONField(_('required permissions'), default=list, blank=True)

    history = HistoricalRecords()

    class Meta:
        verbose_name = _('widget')
        verbose_name_plural = _('widgets')
        ordering = ['dashboard', 'y', 'x']
        indexes = [
            models.Index(fields=['dashboard', 'widget_type']),
        ]

    def __str__(self):
        return f'{self.dashboard.name} - {self.title}'


class Report(TimeStampedUUIDModel, SoftDeleteModel, OwnedModel, OrganizationMixin, ProjectMixin):
    """Report model."""

    class Type(models.TextChoices):
        CUSTOM = 'custom', _('Custom')
        PROJECT_STATUS = 'project_status', _('Project Status')
        SPRINT_REPORT = 'sprint_report', _('Sprint Report')
        VELOCITY = 'velocity', _('Velocity Report')
        BURNDOWN = 'burndown', _('Burndown Report')
        TEAM_PERFORMANCE = 'team_performance', _('Team Performance')
        BUDGET = 'budget', _('Budget Report')
        RESOURCE_UTILIZATION = 'resource_utilization', _('Resource Utilization')
        RISK_REGISTER = 'risk_register', _('Risk Register')
        AUDIT_TRAIL = 'audit_trail', _('Audit Trail')

    class Format(models.TextChoices):
        HTML = 'html', _('HTML')
        PDF = 'pdf', _('PDF')
        EXCEL = 'excel', _('Excel')
        CSV = 'csv', _('CSV')

    name = models.CharField(_('name'), max_length=255)
    description = models.TextField(_('description'), blank=True)
    report_type = models.CharField(_('type'), max_length=30, choices=Type.choices, default=Type.CUSTOM)

    # Template/Configuration
    template = models.TextField(_('template'), blank=True, help_text='Jinja2 template for HTML reports')
    query_config = models.JSONField(_('query config'), default=dict, help_text='Data query configuration')
    parameters = models.JSONField(_('parameters'), default=dict, help_text='Report parameters with defaults')

    # Schedule
    is_scheduled = models.BooleanField(_('scheduled'), default=False)
    schedule_cron = models.CharField(_('schedule cron'), max_length=100, blank=True)
    schedule_timezone = models.CharField(_('schedule timezone'), max_length=50, default='UTC')
    last_generated = models.DateTimeField(_('last generated'), null=True, blank=True)
    next_generation = models.DateTimeField(_('next generation'), null=True, blank=True)

    # Recipients
    email_recipients = models.JSONField(_('email recipients'), default=list, blank=True)
    email_subject = models.CharField(_('email subject'), max_length=255, blank=True)
    email_body = models.TextField(_('email body'), blank=True)

    # Output
    default_format = models.CharField(_('default format'), max_length=10, choices=Format.choices, default=Format.HTML)

    history = HistoricalRecords()

    class Meta:
        verbose_name = _('report')
        verbose_name_plural = _('reports')
        ordering = ['organization', 'name']
        indexes = [
            models.Index(fields=['organization', 'report_type']),
            models.Index(fields=['is_scheduled', 'next_generation']),
        ]

    def __str__(self):
        return self.name


class ReportExecution(TimeStampedModel, UUIDModel):
    """Report execution log."""

    class Status(models.TextChoices):
        PENDING = 'pending', _('Pending')
        RUNNING = 'running', _('Running')
        COMPLETED = 'completed', _('Completed')
        FAILED = 'failed', _('Failed')

    report = models.ForeignKey(
        Report,
        on_delete=models.CASCADE,
        related_name='executions',
    )
    triggered_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='report_executions',
    )
    status = models.CharField(_('status'), max_length=20, choices=Status.choices, default=Status.PENDING)
    format = models.CharField(_('format'), max_length=10, choices=Report.Format.choices, default=Report.Format.HTML)
    parameters = models.JSONField(_('parameters'), default=dict)
    output_file = models.FileField(_('output file'), upload_to='reports/%Y/%m/', blank=True, null=True)
    error_message = models.TextField(_('error message'), blank=True)
    started_at = models.DateTimeField(_('started at'), null=True, blank=True)
    completed_at = models.DateTimeField(_('completed at'), null=True, blank=True)
    duration = models.DurationField(_('duration'), null=True, blank=True)

    class Meta:
        verbose_name = _('report execution')
        verbose_name_plural = _('report executions')
        ordering = ['-created']

    def __str__(self):
        return f'{self.report.name} - {self.status}'


class Chart(TimeStampedUUIDModel, OwnedModel, OrganizationMixin, ProjectMixin):
    """Saved chart configuration."""

    name = models.CharField(_('name'), max_length=255)
    description = models.TextField(_('description'), blank=True)

    # Chart config
    chart_type = models.CharField(_('chart type'), max_length=30)
    data_source = models.CharField(_('data source'), max_length=50)
    query_config = models.JSONField(_('query config'), default=dict)
    visualization_config = models.JSONField(_('visualization config'), default=dict)

    # Sharing
    is_public = models.BooleanField(_('public'), default=False)

    history = HistoricalRecords()

    class Meta:
        verbose_name = _('chart')
        verbose_name_plural = _('charts')
        ordering = ['organization', 'name']

    def __str__(self):
        return self.name


class DashboardTemplate(TimeStampedUUIDModel, OwnedModel, OrganizationMixin):
    """Pre-built dashboard template."""

    class Category(models.TextChoices):
        EXECUTIVE = 'executive', _('Executive')
        PROJECT_MANAGER = 'project_manager', _('Project Manager')
        TEAM_LEAD = 'team_lead', _('Team Lead')
        DEVELOPER = 'developer', _('Developer')
        SCRUM_MASTER = 'scrum_master', _('Scrum Master')
        PRODUCT_OWNER = 'product_owner', _('Product Owner')
        FINANCE = 'finance', _('Finance')
        RESOURCE = 'resource', _('Resource Management')

    name = models.CharField(_('name'), max_length=255)
    description = models.TextField(_('description'), blank=True)
    category = models.CharField(_('category'), max_length=30, choices=Category.choices)
    thumbnail = models.ImageField(_('thumbnail'), upload_to='dashboard_templates/', blank=True, null=True)

    # Template config
    dashboard_config = models.JSONField(_('dashboard config'), default=dict)
    widget_configs = models.JSONField(_('widget configs'), default=list)

    # Visibility
    is_system = models.BooleanField(_('system template'), default=False)
    is_active = models.BooleanField(_('active'), default=True)

    class Meta:
        verbose_name = _('dashboard template')
        verbose_name_plural = _('dashboard templates')
        ordering = ['category', 'name']

    def __str__(self):
        return self.name


class SavedFilter(TimeStampedUUIDModel, OwnedModel, OrganizationMixin, ProjectMixin):
    """Saved filter for tasks, projects, etc."""

    class Context(models.TextChoices):
        TASKS = 'tasks', _('Tasks')
        PROJECTS = 'projects', _('Projects')
        SPRINTS = 'sprints', _('Sprints')
        USERS = 'users', _('Users')
        RISKS = 'risks', _('Risks')
        DOCUMENTS = 'documents', _('Documents')

    name = models.CharField(_('name'), max_length=255)
    description = models.TextField(_('description'), blank=True)
    context = models.CharField(_('context'), max_length=20, choices=Context.choices)
    filter_config = models.JSONField(_('filter config'), default=dict)
    is_default = models.BooleanField(_('default'), default=False)
    is_shared = models.BooleanField(_('shared'), default=False)

    class Meta:
        verbose_name = _('saved filter')
        verbose_name_plural = _('saved filters')
        ordering = ['organization', 'context', 'name']
        unique_together = [['name', 'context', 'project']]

    def __str__(self):
        return f'{self.context}: {self.name}'