"""
Dashboard views with 3D visualization support.
"""
import json
from django.shortcuts import render, get_object_or_404
from django.contrib.auth.mixins import LoginRequiredMixin
from django.views.generic import TemplateView, ListView, DetailView, CreateView, UpdateView, DeleteView
from django.urls import reverse_lazy, reverse
from django.contrib import messages
from django.http import JsonResponse
from django.db.models import Count, Q
from django.utils import timezone

from projects.models import Project, ProjectMember
from tasks.models import Task, KanbanBoard, KanbanColumn
from analytics.models import Dashboard, Widget, Metric, ProjectSnapshot
from dashboard.models import ThreeDScene, ThreeDDataSource, ThreeDObject


class DashboardHomeView(LoginRequiredMixin, TemplateView):
    """Main dashboard home view."""
    template_name = 'dashboard/home.html'
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        
        # Get user's default dashboard
        default_dashboard = Dashboard.objects.filter(
            owner=user, is_default=True
        ).first()
        
        if not default_dashboard:
            default_dashboard = Dashboard.objects.filter(
                Q(owner=user) | Q(shared_with=user), is_default=False
            ).first()
        
        # Get recent projects
        recent_projects = Project.objects.filter(
            members__user=user,
            members__is_active=True,
            is_active=True
        ).select_related('owner').order_by('-updated_at')[:5]
        
        # Get assigned tasks
        my_tasks = Task.objects.filter(
            assignee=user,
            status__in=['backlog', 'todo', 'in_progress', 'in_review']
        ).select_related('project', 'milestone', 'column').order_by('due_date')[:10]
        
        # Get overdue tasks
        overdue_tasks = Task.objects.filter(
            assignee=user,
            status__in=['backlog', 'todo', 'in_progress', 'in_review'],
            due_date__lt=timezone.now().date()
        ).select_related('project')[:5]
        
        # Stats
        user_projects = Project.objects.filter(
            members__user=user,
            members__is_active=True,
            is_active=True
        )
        
        stats = {
            'total_projects': user_projects.count(),
            'active_projects': user_projects.filter(status='active').count(),
            'total_tasks': Task.objects.filter(project__in=user_projects).count(),
            'completed_tasks': Task.objects.filter(
                project__in=user_projects, status='done'
            ).count(),
            'my_tasks': my_tasks.count(),
            'overdue_tasks': overdue_tasks.count(),
        }
        
        context.update({
            'default_dashboard': default_dashboard,
            'recent_projects': recent_projects,
            'my_tasks': my_tasks,
            'overdue_tasks': overdue_tasks,
            'stats': stats,
        })
        return context


class DashboardListView(LoginRequiredMixin, ListView):
    """List all dashboards for user."""
    model = Dashboard
    template_name = 'dashboard/list.html'
    context_object_name = 'dashboards'
    paginate_by = 20
    
    def get_queryset(self):
        user = self.request.user
        return Dashboard.objects.filter(
            Q(owner=user) | Q(shared_with=user) | Q(is_public=True)
        ).distinct().select_related('owner', 'project', 'team').order_by('-is_default', '-updated_at')


class DashboardDetailView(LoginRequiredMixin, DetailView):
    """Dashboard detail view with widgets."""
    model = Dashboard
    template_name = 'dashboard/detail.html'
    context_object_name = 'dashboard'
    
    def get_queryset(self):
        user = self.request.user
        return Dashboard.objects.filter(
            Q(owner=user) | Q(shared_with=user) | Q(is_public=True)
        ).distinct().select_related('owner', 'project', 'team').prefetch_related('widgets__metric')
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        dashboard = self.object
        
        # Get widgets organized by position
        widgets = dashboard.widgets.filter(is_active=True).order_by('position__y', 'position__x')
        
        # Prepare widget data for frontend
        widget_data = []
        for widget in widgets:
            widget_data.append({
                'id': widget.id,
                'name': widget.name,
                'type': widget.widget_type,
                'size': widget.size,
                'position': widget.position,
                'metric_id': widget.metric_id,
                'chart_config': widget.chart_config,
                'color_scheme': widget.color_scheme,
                'enable_3d': widget.enable_3d,
                'camera_config': widget.camera_config,
                'auto_refresh': widget.auto_refresh,
                'refresh_interval': widget.refresh_interval,
            })
        
        context.update({
            'widgets_json': json.dumps(widget_data),
            'dashboard_config': {
                'layout': dashboard.layout,
                'theme': dashboard.theme,
                'enable_3d': dashboard.enable_3d,
                'camera_position': dashboard.camera_position,
                'background_3d': dashboard.background_3d,
            },
            'available_metrics': Metric.objects.filter(is_active=True).order_by('name'),
            'available_projects': Project.objects.filter(
                members__user=self.request.user,
                members__is_active=True
            ).distinct(),
        })
        return context


class Dashboard3DView(LoginRequiredMixin, DetailView):
    """3D Dashboard view."""
    model = Dashboard
    template_name = 'dashboard/detail_3d.html'
    context_object_name = 'dashboard'
    
    def get_queryset(self):
        user = self.request.user
        return Dashboard.objects.filter(
            Q(owner=user) | Q(shared_with=user) | Q(is_public=True)
        ).distinct().select_related('owner', 'project', 'team')
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        dashboard = self.object
        
        # Get 3D scenes for this dashboard/project
        scenes = ThreeDScene.objects.filter(
            Q(project=dashboard.project) | Q(owner=self.request.user),
            is_template=False
        ).select_related('owner', 'project')[:10]
        
        # Get 3D data sources
        data_sources = ThreeDDataSource.objects.filter(is_active=True)
        
        context.update({
            'scenes': scenes,
            'data_sources': data_sources,
            'dashboard_config': {
                'enable_3d': dashboard.enable_3d,
                'camera_position': dashboard.camera_position,
                'background_3d': dashboard.background_3d,
            },
            'threejs_version': 'r160',
        })
        return context


class DashboardCreateView(LoginRequiredMixin, CreateView):
    """Create new dashboard."""
    model = Dashboard
    template_name = 'dashboard/form.html'
    fields = ['name', 'description', 'project', 'team', 'is_public', 'theme', 'enable_3d']
    success_url = reverse_lazy('dashboard:list')
    
    def form_valid(self, form):
        form.instance.owner = self.request.user
        messages.success(self.request, 'Dashboard created successfully.')
        return super().form_valid(form)


class DashboardUpdateView(LoginRequiredMixin, UpdateView):
    """Update dashboard."""
    model = Dashboard
    template_name = 'dashboard/form.html'
    fields = ['name', 'description', 'project', 'team', 'is_public', 'theme', 'enable_3d', 'layout', 'camera_position', 'background_3d']
    success_url = reverse_lazy('dashboard:list')
    
    def get_queryset(self):
        return Dashboard.objects.filter(owner=self.request.user)
    
    def form_valid(self, form):
        messages.success(self.request, 'Dashboard updated successfully.')
        return super().form_valid(form)


class DashboardDeleteView(LoginRequiredMixin, DeleteView):
    """Delete dashboard."""
    model = Dashboard
    template_name = 'dashboard/confirm_delete.html'
    success_url = reverse_lazy('dashboard:list')
    
    def get_queryset(self):
        return Dashboard.objects.filter(owner=self.request.user)
    
    def delete(self, request, *args, **kwargs):
        messages.success(request, 'Dashboard deleted successfully.')
        return super().delete(request, *args, **kwargs)


class WidgetCreateView(LoginRequiredMixin, CreateView):
    """Create new widget."""
    model = Widget
    template_name = 'dashboard/widget_form.html'
    fields = ['name', 'widget_type', 'metric', 'size', 'position', 'chart_config', 'color_scheme', 'enable_3d', 'camera_config', 'auto_refresh', 'refresh_interval']
    
    def get_form(self, form_class=None):
        form = super().get_form(form_class)
        dashboard = get_object_or_404(Dashboard, pk=self.kwargs['dashboard_pk'], owner=self.request.user)
        form.instance.dashboard = dashboard
        form.fields['metric'].queryset = Metric.objects.filter(is_active=True)
        return form
    
    def get_success_url(self):
        return reverse('dashboard:detail', kwargs={'pk': self.object.dashboard.pk})
    
    def form_valid(self, form):
        messages.success(self.request, 'Widget added successfully.')
        return super().form_valid(form)


class WidgetUpdateView(LoginRequiredMixin, UpdateView):
    """Update widget."""
    model = Widget
    template_name = 'dashboard/widget_form.html'
    fields = ['name', 'widget_type', 'metric', 'size', 'position', 'chart_config', 'color_scheme', 'enable_3d', 'camera_config', 'auto_refresh', 'refresh_interval', 'is_active']
    
    def get_queryset(self):
        return Widget.objects.filter(dashboard__owner=self.request.user)
    
    def get_success_url(self):
        return reverse('dashboard:detail', kwargs={'pk': self.object.dashboard.pk})
    
    def form_valid(self, form):
        messages.success(self.request, 'Widget updated successfully.')
        return super().form_valid(form)


class WidgetDeleteView(LoginRequiredMixin, DeleteView):
    """Delete widget."""
    model = Widget
    template_name = 'dashboard/widget_confirm_delete.html'
    
    def get_queryset(self):
        return Widget.objects.filter(dashboard__owner=self.request.user)
    
    def get_success_url(self):
        return reverse('dashboard:detail', kwargs={'pk': self.object.dashboard.pk})
    
    def delete(self, request, *args, **kwargs):
        messages.success(request, 'Widget deleted successfully.')
        return super().delete(request, *args, **kwargs)


# 3D Scene Views
class ThreeDSceneListView(LoginRequiredMixin, ListView):
    """List 3D scenes."""
    model = ThreeDScene
    template_name = 'dashboard/3d_scene_list.html'
    context_object_name = 'scenes'
    paginate_by = 20
    
    def get_queryset(self):
        user = self.request.user
        return ThreeDScene.objects.filter(
            Q(owner=user) | Q(project__members__user=user, project__members__is_active=True) | Q(is_public=True)
        ).distinct().select_related('owner', 'project').order_by('-updated_at')


class ThreeDSceneDetailView(LoginRequiredMixin, DetailView):
    """3D Scene detail view."""
    model = ThreeDScene
    template_name = 'dashboard/3d_scene_detail.html'
    context_object_name = 'scene'
    
    def get_queryset(self):
        user = self.request.user
        return ThreeDScene.objects.filter(
            Q(owner=user) | Q(project__members__user=user, project__members__is_active=True) | Q(is_public=True)
        ).distinct().select_related('owner', 'project')
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        scene = self.object
        
        # Get data sources for this scene type
        data_sources = ThreeDDataSource.objects.filter(is_active=True)
        
        # Get available objects
        objects = ThreeDObject.objects.filter(is_template=True).order_by('object_type', 'name')
        
        context.update({
            'scene_config': json.dumps(scene.scene_config),
            'camera_config': json.dumps(scene.camera_config or scene.get_default_camera_config()),
            'renderer_config': json.dumps(scene.renderer_config or scene.get_default_renderer_config()),
            'objects_config': json.dumps(scene.objects_config),
            'animation_config': json.dumps(scene.animation_config),
            'data_sources': data_sources,
            'available_objects': objects,
            'enable_controls': scene.enable_controls,
            'enable_selection': scene.enable_selection,
            'enable_hover': scene.enable_hover,
            'auto_rotate': scene.auto_rotate,
            'rotation_speed': scene.rotation_speed,
        })
        return context


class ThreeDSceneCreateView(LoginRequiredMixin, CreateView):
    """Create 3D scene."""
    model = ThreeDScene
    template_name = 'dashboard/3d_scene_form.html'
    fields = ['name', 'description', 'scene_type', 'project', 'scene_config', 'camera_config', 'renderer_config', 'objects_config', 'animation_config', 'enable_controls', 'enable_selection', 'enable_hover', 'auto_rotate', 'rotation_speed', 'is_public', 'is_template']
    success_url = reverse_lazy('dashboard:3d_scene_list')
    
    def form_valid(self, form):
        form.instance.owner = self.request.user
        messages.success(self.request, '3D Scene created successfully.')
        return super().form_valid(form)


class ThreeDSceneUpdateView(LoginRequiredMixin, UpdateView):
    """Update 3D scene."""
    model = ThreeDScene
    template_name = 'dashboard/3d_scene_form.html'
    fields = ['name', 'description', 'scene_type', 'project', 'scene_config', 'camera_config', 'renderer_config', 'objects_config', 'animation_config', 'enable_controls', 'enable_selection', 'enable_hover', 'auto_rotate', 'rotation_speed', 'is_public', 'is_template']
    
    def get_queryset(self):
        return ThreeDScene.objects.filter(owner=self.request.user)
    
    def get_success_url(self):
        return reverse('dashboard:3d_scene_detail', kwargs={'pk': self.object.pk})
    
    def form_valid(self, form):
        messages.success(self.request, '3D Scene updated successfully.')
        return super().form_valid(form)


# API Views for 3D Data
def dashboard_data_api(request, pk):
    """API endpoint for dashboard widget data."""
    dashboard = get_object_or_404(Dashboard, pk=pk)
    
    # Check permissions
    if not (dashboard.owner == request.user or request.user in dashboard.shared_with.all() or dashboard.is_public):
        return JsonResponse({'error': 'Permission denied'}, status=403)
    
    widget_id = request.GET.get('widget_id')
    if widget_id:
        widget = get_object_or_404(Widget, pk=widget_id, dashboard=dashboard)
        data = get_widget_data(widget, request)
        return JsonResponse(data)
    
    # Return all widget data
    widgets = dashboard.widgets.filter(is_active=True)
    data = {}
    for widget in widgets:
        data[widget.id] = get_widget_data(widget, request)
    
    return JsonResponse({'widgets': data})


def project_3d_data_api(request, project_id):
    """API endpoint for project 3D visualization data."""
    project = get_object_or_404(Project, pk=project_id)
    
    # Check permissions
    if not project.members.filter(user=request.user, is_active=True).exists():
        return JsonResponse({'error': 'Permission denied'}, status=403)
    
    # Get data source
    source_id = request.GET.get('source_id')
    if source_id:
        data_source = get_object_or_404(ThreeDDataSource, pk=source_id, is_active=True)
        data = get_3d_data_source_data(data_source, project, request)
    else:
        # Default project 3D data
        data = get_default_project_3d_data(project)
    
    return JsonResponse(data)


def get_widget_data(widget, request):
    """Get data for a specific widget."""
    from analytics.models import Metric
    from django.db.models import Count, Avg, Sum, Min, Max
    from tasks.models import Task
    from projects.models import Project
    
    if widget.metric:
        metric = widget.metric
        # Build queryset based on metric
        from django.apps import apps
        model = apps.get_model(metric.model_name)
        qs = model.objects.all()
        
        # Apply filters
        filters = metric.filter_conditions.copy()
        if widget.data_source:
            filters.update(widget.data_source)
        
        # Add project filter if dashboard has project
        if widget.dashboard.project:
            filters['project'] = widget.dashboard.project
        
        qs = qs.filter(**filters)
        
        # Calculate metric
        if metric.metric_type == 'count':
            value = qs.count()
        elif metric.metric_type == 'sum':
            value = qs.aggregate(v=Sum(metric.field_name))['v'] or 0
        elif metric.metric_type == 'avg':
            value = qs.aggregate(v=Avg(metric.field_name))['v'] or 0
        elif metric.metric_type == 'min':
            value = qs.aggregate(v=Min(metric.field_name))['v'] or 0
        elif metric.metric_type == 'max':
            value = qs.aggregate(v=Max(metric.field_name))['v'] or 0
        else:
            value = 0
        
        return {
            'value': value,
            'formatted': metric.format_string.format(value=value),
            'unit': metric.unit,
            'color': metric.color,
        }
    
    # Custom data source
    if widget.data_source:
        # Handle custom data sources
        pass
    
    return {'value': 0, 'formatted': '0', 'unit': '', 'color': widget.color_scheme}


def get_default_project_3d_data(project):
    """Get default 3D data for project visualization."""
    from tasks.models import Task
    from projects.models import Milestone
    
    tasks = Task.objects.filter(project=project).select_related('assignee', 'milestone', 'column')
    milestones = Milestone.objects.filter(project=project)
    
    # Organize tasks by status for 3D columns
    status_groups = {}
    for task in tasks:
        status = task.status
        if status not in status_groups:
            status_groups[status] = []
        status_groups[status].append({
            'id': task.id,
            'key': task.task_key,
            'title': task.title,
            'priority': task.priority,
            'assignee': task.assignee.get_full_name() if task.assignee else None,
            'due_date': task.due_date.isoformat() if task.due_date else None,
            'progress': task.progress,
            'position_3d': task.position_3d,
            'color_3d': task.color_3d,
        })
    
    milestone_data = []
    for ms in milestones:
        milestone_data.append({
            'id': ms.id,
            'name': ms.name,
            'due_date': ms.due_date.isoformat() if ms.due_date else None,
            'is_completed': ms.is_completed,
            'progress': ms.progress_percentage,
            'position_3d': ms.position_3d,
            'color': ms.color,
        })
    
    return {
        'project': {
            'id': project.id,
            'name': project.name,
            'key': project.key,
            'progress': project.progress_percentage,
            'primary_color': project.primary_color,
            'secondary_color': project.secondary_color,
        },
        'tasks_by_status': status_groups,
        'milestones': milestone_data,
        'timestamp': timezone.now().isoformat(),
    }


def get_3d_data_source_data(data_source, project, request):
    """Get data from a 3D data source."""
    # This would execute the data source query and transform
    # For now, return default data
    return get_default_project_3d_data(project)


# HTMX Partial Views
def dashboard_widget_partial(request, widget_id):
    """Render widget partial for HTMX."""
    widget = get_object_or_404(Widget, pk=widget_id, dashboard__owner=request.user)
    data = get_widget_data(widget, request)
    return render(request, 'dashboard/partials/widget.html', {'widget': widget, 'data': data})


def project_stats_partial(request, project_id):
    """Render project stats partial for HTMX."""
    project = get_object_or_404(Project, pk=project_id, members__user=request.user, members__is_active=True)
    
    stats = {
        'total_tasks': project.tasks.count(),
        'completed_tasks': project.tasks.filter(status='done').count(),
        'in_progress_tasks': project.tasks.filter(status='in_progress').count(),
        'overdue_tasks': project.tasks.filter(
            status__in=['backlog', 'todo', 'in_progress', 'in_review'],
            due_date__lt=timezone.now().date()
        ).count(),
        'progress': project.progress_percentage,
        'members_count': project.members.filter(is_active=True).count(),
        'milestones_total': project.milestones.count(),
        'milestones_completed': project.milestones.filter(is_completed=True).count(),
    }
    
    return render(request, 'dashboard/partials/project_stats.html', {'project': project, 'stats': stats})


def task_list_partial(request, project_id):
    """Render task list partial for HTMX."""
    project = get_object_or_404(Project, pk=project_id, members__user=request.user, members__is_active=True)
    
    status = request.GET.get('status')
    assignee = request.GET.get('assignee')
    priority = request.GET.get('priority')
    
    tasks = Task.objects.filter(project=project).select_related('assignee', 'milestone', 'column').prefetch_related('tags')
    
    if status:
        tasks = tasks.filter(status=status)
    if assignee:
        tasks = tasks.filter(assignee_id=assignee)
    if priority:
        tasks = tasks.filter(priority=priority)
    
    tasks = tasks.order_by('position', '-priority', 'due_date')[:50]
    
    return render(request, 'dashboard/partials/task_list.html', {'project': project, 'tasks': tasks})