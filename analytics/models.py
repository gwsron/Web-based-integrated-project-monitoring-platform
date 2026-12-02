"""
Models for Analytics and Reporting.
"""
from django.db import models
from django.conf import settings
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from teams.models import User, Team
from projects.models import Project
from tasks.models import Task


class Report(models.Model):
    """
    Saved reports.
    """
    REPORT_TYPES = [
        ('project_overview', 'Project Overview'),
        ('team_performance', 'Team Performance'),
        ('task_analytics', 'Task Analytics'),
        ('time_tracking', 'Time Tracking'),
        ('burndown', 'Burndown Chart'),
        ('velocity', 'Velocity Report'),
        ('custom', 'Custom Report'),
    ]
    
    FORMAT_CHOICES = [
        ('html', 'HTML'),
        ('pdf', 'PDF'),
        ('csv', 'CSV'),
        ('json', 'JSON'),
    ]
    
    name = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    report_type = models.CharField(max_length=30, choices=REPORT_TYPES)
    
    # Ownership
    owner = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        related_name='owned_reports'
    )
    project = models.ForeignKey(
        Project,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='reports'
    )
    team = models.ForeignKey(
        Team,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='reports'
    )
    
    # Configuration
    filters = models.JSONField(default=dict, blank=True)
    date_range = models.JSONField(default=dict, blank=True)
    group_by = models.CharField(max_length=50, blank=True)
    metrics = models.JSONField(default=list, blank=True)
    
    # Sharing
    is_public = models.BooleanField(default=False)
    shared_with = models.ManyToManyField(
        User,
        blank=True,
        related_name='shared_reports'
    )
    
    # Scheduling
    is_scheduled = models.BooleanField(default=False)
    schedule_frequency = models.CharField(
        max_length=20,
        choices=[
            ('daily', 'Daily'),
            ('weekly', 'Weekly'),
            ('monthly', 'Monthly'),
        ],
        blank=True
    )
    schedule_recipients = models.ManyToManyField(
        User,
        blank=True,
        related_name='scheduled_reports'
    )
    last_generated = models.DateTimeField(null=True, blank=True)
    next_generation = models.DateTimeField(null=True, blank=True)
    
    # Output
    default_format = models.CharField(max_length=10, choices=FORMAT_CHOICES, default='html')
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'reports'
        verbose_name = _('Report')
        verbose_name_plural = _('Reports')
        ordering = ['-updated_at']
    
    def __str__(self):
        return self.name


class Metric(models.Model):
    """
    Predefined metrics for dashboards.
    """
    METRIC_TYPES = [
        ('count', 'Count'),
        ('sum', 'Sum'),
        ('avg', 'Average'),
        ('min', 'Minimum'),
        ('max', 'Maximum'),
        ('percentage', 'Percentage'),
        ('ratio', 'Ratio'),
        ('trend', 'Trend'),
    ]
    
    name = models.CharField(max_length=100)
    description = models.TextField(blank=True)
    metric_type = models.CharField(max_length=20, choices=METRIC_TYPES)
    
    # Calculation
    model_name = models.CharField(max_length=50, help_text="Django model to query")
    field_name = models.CharField(max_length=100, help_text="Field to aggregate")
    filter_conditions = models.JSONField(default=dict, blank=True)
    group_by_field = models.CharField(max_length=100, blank=True)
    
    # Display
    format_string = models.CharField(max_length=50, default='{value}')
    unit = models.CharField(max_length=20, blank=True)
    precision = models.PositiveIntegerField(default=2)
    color = models.CharField(max_length=7, default='#3b82f6')
    icon = models.CharField(max_length=50, blank=True)
    
    # 3D Visualization
    visualization_3d = models.CharField(
        max_length=30,
        choices=[
            ('bar', '3D Bar Chart'),
            ('line', '3D Line Chart'),
            ('scatter', '3D Scatter Plot'),
            ('surface', '3D Surface'),
            ('network', '3D Network Graph'),
            ('none', 'No 3D'),
        ],
        default='none'
    )
    
    is_active = models.BooleanField(default=True)
    is_system = models.BooleanField(default=False)
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'metrics'
        verbose_name = _('Metric')
        verbose_name_plural = _('Metrics')
        ordering = ['name']
    
    def __str__(self):
        return self.name
    
    def calculate(self, queryset=None, **extra_filters):
        """Calculate the metric value."""
        from django.apps import apps
        model = apps.get_model(self.model_name)
        qs = queryset or model.objects.all()
        
        # Apply filter conditions
        filters = self.filter_conditions.copy()
        filters.update(extra_filters)
        qs = qs.filter(**filters)
        
        # Calculate based on type
        if self.metric_type == 'count':
            value = qs.count()
        elif self.metric_type == 'sum':
            from django.db.models import Sum
            value = qs.aggregate(value=Sum(self.field_name))['value'] or 0
        elif self.metric_type == 'avg':
            from django.db.models import Avg
            value = qs.aggregate(value=Avg(self.field_name))['value'] or 0
        elif self.metric_type == 'min':
            from django.db.models import Min
            value = qs.aggregate(value=Min(self.field_name))['value'] or 0
        elif self.metric_type == 'max':
            from django.db.models import Max
            value = qs.aggregate(value=Max(self.field_name))['value'] or 0
        elif self.metric_type == 'percentage':
            # Requires numerator and denominator fields in filter_conditions
            pass  # Implemented in subclasses
        elif self.metric_type == 'ratio':
            pass  # Implemented in subclasses
        elif self.metric_type == 'trend':
            pass  # Implemented in subclasses
        
        return value


class Dashboard(models.Model):
    """
    Custom dashboards with widgets.
    """
    name = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    
    # Ownership
    owner = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        related_name='owned_dashboards'
    )
    project = models.ForeignKey(
        Project,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='dashboards'
    )
    team = models.ForeignKey(
        Team,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='dashboards'
    )
    
    # Settings
    is_default = models.BooleanField(default=False)
    is_public = models.BooleanField(default=False)
    shared_with = models.ManyToManyField(
        User,
        blank=True,
        related_name='shared_dashboards'
    )
    
    # Layout
    layout = models.JSONField(default=dict, blank=True, help_text="Grid layout configuration")
    theme = models.CharField(
        max_length=20,
        choices=[
            ('light', 'Light'),
            ('dark', 'Dark'),
            ('auto', 'Auto'),
        ],
        default='auto'
    )
    
    # 3D Settings
    enable_3d = models.BooleanField(default=True)
    camera_position = models.JSONField(default=dict, blank=True)
    background_3d = models.CharField(max_length=50, blank=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'dashboards'
        verbose_name = _('Dashboard')
        verbose_name_plural = _('Dashboards')
        ordering = ['-is_default', '-updated_at']
    
    def __str__(self):
        return self.name
    
    def get_absolute_url(self):
        from django.urls import reverse
        return reverse('dashboard:detail', kwargs={'pk': self.pk})
    
    def get_3d_url(self):
        from django.urls import reverse
        return reverse('dashboard:detail_3d', kwargs={'pk': self.pk})


class Widget(models.Model):
    """
    Dashboard widgets.
    """
    WIDGET_TYPES = [
        ('metric', 'Metric Card'),
        ('chart_line', 'Line Chart'),
        ('chart_bar', 'Bar Chart'),
        ('chart_pie', 'Pie Chart'),
        ('chart_doughnut', 'Doughnut Chart'),
        ('chart_area', 'Area Chart'),
        ('chart_radar', 'Radar Chart'),
        ('chart_scatter', 'Scatter Plot'),
        ('chart_heatmap', 'Heatmap'),
        ('table', 'Data Table'),
        ('list', 'Task List'),
        ('kanban', 'Kanban Board'),
        ('gantt', 'Gantt Chart'),
        ('calendar', 'Calendar'),
        ('activity', 'Activity Feed'),
        ('progress', 'Progress Ring'),
        ('3d_chart', '3D Chart'),
        ('3d_network', '3D Network Graph'),
        ('3d_scatter', '3D Scatter Plot'),
        ('custom', 'Custom HTML'),
    ]
    
    SIZE_CHOICES = [
        ('xs', 'Extra Small (1x1)'),
        ('sm', 'Small (2x1)'),
        ('md', 'Medium (2x2)'),
        ('lg', 'Large (4x2)'),
        ('xl', 'Extra Large (4x4)'),
        ('full', 'Full Width (12x1)'),
    ]
    
    dashboard = models.ForeignKey(
        Dashboard,
        on_delete=models.CASCADE,
        related_name='widgets'
    )
    name = models.CharField(max_length=200)
    widget_type = models.CharField(max_length=30, choices=WIDGET_TYPES)
    
    # Data source
    metric = models.ForeignKey(
        Metric,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='widgets'
    )
    data_source = models.JSONField(default=dict, blank=True, help_text="Custom data source config")
    
    # Display
    size = models.CharField(max_length=10, choices=SIZE_CHOICES, default='md')
    position = models.JSONField(default=dict, blank=True, help_text="Grid position {x, y}")
    
    # Chart settings
    chart_config = models.JSONField(default=dict, blank=True)
    color_scheme = models.CharField(max_length=50, default='default')
    show_legend = models.BooleanField(default=True)
    show_tooltip = models.BooleanField(default=True)
    animation_enabled = models.BooleanField(default=True)
    
    # 3D Settings
    enable_3d = models.BooleanField(default=False)
    camera_config = models.JSONField(default=dict, blank=True)
    
    # Refresh
    auto_refresh = models.BooleanField(default=False)
    refresh_interval = models.PositiveIntegerField(default=60, help_text="Seconds")
    
    is_active = models.BooleanField(default=True)
    order = models.PositiveIntegerField(default=0)
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'widgets'
        verbose_name = _('Widget')
        verbose_name_plural = _('Widgets')
        ordering = ['dashboard', 'order']
    
    def __str__(self):
        return f"{self.dashboard} - {self.name}"


class AnalyticsEvent(models.Model):
    """
    Analytics event tracking for user behavior.
    """
    EVENT_TYPES = [
        ('page_view', 'Page View'),
        ('button_click', 'Button Click'),
        ('task_create', 'Task Create'),
        ('task_update', 'Task Update'),
        ('task_complete', 'Task Complete'),
        ('project_create', 'Project Create'),
        ('dashboard_view', 'Dashboard View'),
        ('report_generate', 'Report Generate'),
        ('export_data', 'Export Data'),
        ('search', 'Search'),
        ('filter_apply', 'Filter Apply'),
        ('view_3d', '3D View'),
    ]
    
    user = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='analytics_events'
    )
    session_id = models.CharField(max_length=100, blank=True)
    event_type = models.CharField(max_length=30, choices=EVENT_TYPES)
    event_name = models.CharField(max_length=100)
    
    # Context
    project = models.ForeignKey(
        Project,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='analytics_events'
    )
    task = models.ForeignKey(
        Task,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='analytics_events'
    )
    dashboard = models.ForeignKey(
        Dashboard,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='analytics_events'
    )
    
    # Properties
    properties = models.JSONField(default=dict, blank=True)
    
    # Technical
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.TextField(blank=True)
    referrer = models.TextField(blank=True)
    url = models.TextField(blank=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        db_table = 'analytics_events'
        verbose_name = _('Analytics Event')
        verbose_name_plural = _('Analytics Events')
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['event_type', 'created_at']),
            models.Index(fields=['user', 'created_at']),
            models.Index(fields=['project', 'created_at']),
            models.Index(fields=['session_id']),
        ]
    
    def __str__(self):
        return f"{self.event_type}: {self.event_name}"


class ProjectSnapshot(models.Model):
    """
    Daily project snapshots for historical analytics.
    """
    project = models.ForeignKey(
        Project,
        on_delete=models.CASCADE,
        related_name='snapshots'
    )
    date = models.DateField()
    
    # Task metrics
    total_tasks = models.PositiveIntegerField(default=0)
    completed_tasks = models.PositiveIntegerField(default=0)
    in_progress_tasks = models.PositiveIntegerField(default=0)
    overdue_tasks = models.PositiveIntegerField(default=0)
    
    # Time metrics
    total_estimated_hours = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    total_logged_hours = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    
    # Team metrics
    active_members = models.PositiveIntegerField(default=0)
    
    # Progress
    progress_percentage = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    
    # 3D Metrics (for 3D dashboard historical view)
    metrics_3d = models.JSONField(default=dict, blank=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        db_table = 'project_snapshots'
        verbose_name = _('Project Snapshot')
        verbose_name_plural = _('Project Snapshots')
        unique_together = ['project', 'date']
        ordering = ['-date']
        indexes = [
            models.Index(fields=['project', 'date']),
        ]
    
    def __str__(self):
        return f"{self.project} - {self.date}"