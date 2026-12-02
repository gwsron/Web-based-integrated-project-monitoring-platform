"""
Views for Analytics app.
"""
import json
from datetime import timedelta
from django.shortcuts import render, get_object_or_404
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.views.generic import ListView, DetailView, CreateView, UpdateView, DeleteView
from django.urls import reverse_lazy, reverse
from django.contrib import messages
from django.http import JsonResponse, HttpResponse
from django.db.models import Count, Avg, Sum, Q, F
from django.utils import timezone
from django.template.loader import render_to_string

from analytics.models import Report, Metric, Dashboard, Widget, AnalyticsEvent, ProjectSnapshot
from analytics.forms import ReportForm, MetricForm
from projects.models import Project
from tasks.models import Task
from teams.models import User, Team


class ReportListView(LoginRequiredMixin, ListView):
    """List reports."""
    model = Report
    template_name = 'analytics/report_list.html'
    context_object_name = 'reports'
    paginate_by = 20
    
    def get_queryset(self):
        user = self.request.user
        return Report.objects.filter(
            Q(owner=user) | Q(shared_with=user) | Q(is_public=True)
        ).distinct().select_related('owner', 'project', 'team').order_by('-updated_at')


class ReportDetailView(LoginRequiredMixin, DetailView):
    """Report detail view."""
    model = Report
    template_name = 'analytics/report_detail.html'
    context_object_name = 'report'
    
    def get_queryset(self):
        user = self.request.user
        return Report.objects.filter(
            Q(owner=user) | Q(shared_with=user) | Q(is_public=True)
        ).distinct().select_related('owner', 'project', 'team')
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        report = self.object
        
        # Generate report data
        data = generate_report_data(report)
        context['report_data'] = data
        context['report_data_json'] = json.dumps(data, default=str)
        
        return context


class ReportCreateView(LoginRequiredMixin, CreateView):
    """Create report."""
    model = Report
    form_class = ReportForm
    template_name = 'analytics/report_form.html'
    success_url = reverse_lazy('analytics:report_list')
    
    def form_valid(self, form):
        form.instance.owner = self.request.user
        messages.success(self.request, 'Report created successfully.')
        return super().form_valid(form)


class ReportUpdateView(LoginRequiredMixin, UserPassesTestMixin, UpdateView):
    """Update report."""
    model = Report
    form_class = ReportForm
    template_name = 'analytics/report_form.html'
    
    def test_func(self):
        report = self.get_object()
        return report.owner == self.request.user
    
    def get_success_url(self):
        return reverse('analytics:report_detail', kwargs={'pk': self.object.pk})
    
    def form_valid(self, form):
        messages.success(self.request, 'Report updated successfully.')
        return super().form_valid(form)


class ReportDeleteView(LoginRequiredMixin, UserPassesTestMixin, DeleteView):
    """Delete report."""
    model = Report
    template_name = 'analytics/report_confirm_delete.html'
    success_url = reverse_lazy('analytics:report_list')
    
    def test_func(self):
        report = self.get_object()
        return report.owner == self.request.user
    
    def delete(self, request, *args, **kwargs):
        messages.success(request, 'Report deleted successfully.')
        return super().delete(request, *args, **kwargs)


# Metrics
class MetricListView(LoginRequiredMixin, ListView):
    """List metrics."""
    model = Metric
    template_name = 'analytics/metric_list.html'
    context_object_name = 'metrics'
    paginate_by = 30
    
    def get_queryset(self):
        return Metric.objects.filter(is_active=True).order_by('name')


class MetricCreateView(LoginRequiredMixin, CreateView):
    """Create metric."""
    model = Metric
    form_class = MetricForm
    template_name = 'analytics/metric_form.html'
    success_url = reverse_lazy('analytics:metric_list')
    
    def form_valid(self, form):
        messages.success(self.request, 'Metric created successfully.')
        return super().form_valid(form)


# Analytics Dashboard (separate from main dashboard)
class AnalyticsDashboardView(LoginRequiredMixin, TemplateView):
    """Analytics dashboard with charts."""
    template_name = 'analytics/dashboard.html'
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        
        # Get user's projects
        projects = Project.objects.filter(
            members__user=user,
            members__is_active=True,
            is_active=True
        )
        
        # Time range
        days = int(self.request.GET.get('days', 30))
        start_date = timezone.now().date() - timedelta(days=days)
        
        # Task metrics over time
        task_trends = get_task_trends(projects, start_date, days)
        
        # Project health
        project_health = get_project_health(projects)
        
        # Team performance
        team_performance = get_team_performance(projects)
        
        # Time tracking
        time_tracking = get_time_tracking_data(projects, start_date)
        
        context.update({
            'projects': projects,
            'days': days,
            'task_trends': json.dumps(task_trends),
            'project_health': project_health,
            'team_performance': team_performance,
            'time_tracking': time_tracking,
        })
        return context


# Helper functions for analytics
def generate_report_data(report):
    """Generate data for a report."""
    from django.apps import apps
    from django.db.models import Count, Sum, Avg
    
    # Base queryset
    if report.project:
        projects = [report.project]
    elif report.team:
        projects = list(report.team.projects.filter(is_active=True))
    else:
        projects = Project.objects.filter(
            members__user=report.owner,
            members__is_active=True
        )
    
    project_ids = [p.id for p in projects]
    
    data = {
        'report': {
            'name': report.name,
            'type': report.report_type,
            'generated_at': timezone.now().isoformat(),
        },
        'summary': {},
        'charts': {},
        'tables': {},
    }
    
    if report.report_type == 'project_overview':
        tasks = Task.objects.filter(project_id__in=project_ids)
        
        data['summary'] = {
            'total_projects': len(projects),
            'total_tasks': tasks.count(),
            'completed_tasks': tasks.filter(status='done').count(),
            'in_progress_tasks': tasks.filter(status='in_progress').count(),
            'overdue_tasks': tasks.filter(
                status__in=['backlog', 'todo', 'in_progress', 'in_review'],
                due_date__lt=timezone.now().date()
            ).count(),
        }
        
        # Status distribution
        status_dist = tasks.values('status').annotate(count=Count('id'))
        data['charts']['status_distribution'] = {
            'labels': [s['status'] for s in status_dist],
            'data': [s['count'] for s in status_dist],
        }
        
        # Priority distribution
        priority_dist = tasks.values('priority').annotate(count=Count('id'))
        data['charts']['priority_distribution'] = {
            'labels': [p['priority'] for p in priority_dist],
            'data': [p['count'] for p in priority_dist],
        }
        
    elif report.report_type == 'task_analytics':
        tasks = Task.objects.filter(project_id__in=project_ids)
        
        # Tasks by assignee
        assignee_stats = tasks.exclude(assignee=None).values(
            'assignee__username', 'assignee__first_name', 'assignee__last_name'
        ).annotate(
            total=Count('id'),
            completed=Count('id', filter=Q(status='done')),
            overdue=Count('id', filter=Q(
                status__in=['backlog', 'todo', 'in_progress', 'in_review'],
                due_date__lt=timezone.now().date()
            ))
        ).order_by('-total')[:10]
        
        data['tables']['assignee_performance'] = list(assignee_stats)
        
        # Completion rate over time
        completion_trend = get_completion_trend(tasks)
        data['charts']['completion_trend'] = completion_trend
        
    elif report.report_type == 'time_tracking':
        from tasks.models import TimeEntry
        entries = TimeEntry.objects.filter(task__project_id__in=project_ids)
        
        data['summary'] = {
            'total_hours': float(entries.aggregate(total=Sum('hours'))['total'] or 0),
            'billable_hours': float(entries.filter(is_billable=True).aggregate(total=Sum('hours'))['total'] or 0),
            'entries_count': entries.count(),
            'avg_hours_per_entry': float(entries.aggregate(avg=Avg('hours'))['avg'] or 0),
        }
        
        # Hours by project
        project_hours = entries.values('task__project__name').annotate(
            hours=Sum('hours')
        ).order_by('-hours')
        
        data['charts']['hours_by_project'] = {
            'labels': [p['task__project__name'] for p in project_hours],
            'data': [float(p['hours']) for p in project_hours],
        }
        
        # Hours by user
        user_hours = entries.values('user__username', 'user__first_name', 'user__last_name').annotate(
            hours=Sum('hours')
        ).order_by('-hours')[:10]
        
        data['charts']['hours_by_user'] = {
            'labels': [f"{u['user__first_name']} {u['user__last_name']}".strip() or u['user__username'] for u in user_hours],
            'data': [float(u['hours']) for u in user_hours],
        }
    
    return data


def get_task_trends(projects, start_date, days):
    """Get task creation/completion trends."""
    from tasks.models import Task
    from django.db.models import Count
    from django.db.models.functions import TruncDate
    
    project_ids = [p.id for p in projects]
    
    # Daily created tasks
    created = Task.objects.filter(
        project_id__in=project_ids,
        created_at__date__gte=start_date
    ).annotate(
        date=TruncDate('created_at')
    ).values('date').annotate(count=Count('id')).order_by('date')
    
    # Daily completed tasks
    completed = Task.objects.filter(
        project_id__in=project_ids,
        status='done',
        completed_at__date__gte=start_date
    ).annotate(
        date=TruncDate('completed_at')
    ).values('date').annotate(count=Count('id')).order_by('date')
    
    # Build date range
    date_range = []
    current = start_date
    while current <= timezone.now().date():
        date_range.append(current.isoformat())
        current += timedelta(days=1)
    
    created_dict = {c['date'].isoformat(): c['count'] for c in created}
    completed_dict = {c['date'].isoformat(): c['count'] for c in completed}
    
    return {
        'labels': date_range,
        'created': [created_dict.get(d, 0) for d in date_range],
        'completed': [completed_dict.get(d, 0) for d in date_range],
    }


def get_completion_trend(tasks):
    """Get task completion trend."""
    from django.db.models import Count
    from django.db.models.functions import TruncDate
    
    completed = tasks.filter(status='done').annotate(
        date=TruncDate('completed_at')
    ).values('date').annotate(count=Count('id')).order_by('date')
    
    dates = [c['date'].isoformat() for c in completed]
    counts = [c['count'] for c in completed]
    
    # Cumulative
    cumulative = []
    total = 0
    for c in counts:
        total += c
        cumulative.append(total)
    
    return {
        'labels': dates,
        'daily': counts,
        'cumulative': cumulative,
    }


def get_project_health(projects):
    """Calculate project health metrics."""
    health_data = []
    
    for project in projects:
        tasks = project.tasks.all()
        total = tasks.count()
        completed = tasks.filter(status='done').count()
        overdue = tasks.filter(
            status__in=['backlog', 'todo', 'in_progress', 'in_review'],
            due_date__lt=timezone.now().date()
        ).count()
        
        progress = (completed / total * 100) if total > 0 else 0
        overdue_rate = (overdue / total * 100) if total > 0 else 0
        
        # Health score
        health_score = 100
        health_score -= overdue_rate * 2
        health_score -= (100 - progress) * 0.5
        health_score = max(0, min(100, health_score))
        
        if health_score >= 80:
            status = 'healthy'
        elif health_score >= 60:
            status = 'at_risk'
        else:
            status = 'critical'
        
        health_data.append({
            'project': project,
            'progress': round(progress, 1),
            'overdue_count': overdue,
            'overdue_rate': round(overdue_rate, 1),
            'health_score': round(health_score, 1),
            'status': status,
        })
    
    return sorted(health_data, key=lambda x: x['health_score'])


def get_team_performance(projects):
    """Get team performance metrics."""
    from tasks.models import TimeEntry
    from django.db.models import Sum, Avg
    
    project_ids = [p.id for p in projects]
    
    # Get all members
    members = User.objects.filter(
        project_memberships__project_id__in=project_ids,
        project_memberships__is_active=True
    ).distinct()
    
    performance = []
    for member in members:
        assigned = Task.objects.filter(assignee=member, project_id__in=project_ids)
        completed = assigned.filter(status='done')
        overdue = assigned.filter(
            status__in=['backlog', 'todo', 'in_progress', 'in_review'],
            due_date__lt=timezone.now().date()
        )
        
        # Time tracking
        time_entries = TimeEntry.objects.filter(user=member, task__project_id__in=project_ids)
        total_hours = float(time_entries.aggregate(total=Sum('hours'))['total'] or 0)
        
        performance.append({
            'user': member,
            'assigned_count': assigned.count(),
            'completed_count': completed.count(),
            'overdue_count': overdue.count(),
            'completion_rate': round(completed.count() / assigned.count() * 100, 1) if assigned.count() > 0 else 0,
            'total_hours': total_hours,
        })
    
    return sorted(performance, key=lambda x: x['completion_rate'], reverse=True)


def get_time_tracking_data(projects, start_date):
    """Get time tracking analytics."""
    from tasks.models import TimeEntry
    from django.db.models import Sum, Avg
    from django.db.models.functions import TruncDate
    
    project_ids = [p.id for p in projects]
    
    entries = TimeEntry.objects.filter(
        task__project_id__in=project_ids,
        date__gte=start_date
    )
    
    # Daily hours
    daily = entries.annotate(
        date=TruncDate('date')
    ).values('date').annotate(
        hours=Sum('hours')
    ).order_by('date')
    
    # By project
    by_project = entries.values('task__project__name').annotate(
        hours=Sum('hours')
    ).order_by('-hours')
    
    return {
        'daily_labels': [d['date'].isoformat() for d in daily],
        'daily_hours': [float(d['hours']) for d in daily],
        'project_labels': [p['task__project__name'] for p in by_project],
        'project_hours': [float(p['hours']) for p in by_project],
        'total_hours': float(entries.aggregate(total=Sum('hours'))['total'] or 0),
        'avg_daily': float(entries.aggregate(avg=Avg('hours'))['avg'] or 0),
    }


# API Views
def report_data_api(request, pk):
    """API for report data."""
    report = get_object_or_404(Report, pk=pk)
    
    # Check permissions
    if not (report.owner == request.user or request.user in report.shared_with.all() or report.is_public):
        return JsonResponse({'error': 'Permission denied'}, status=403)
    
    data = generate_report_data(report)
    return JsonResponse(data, json_dumps_params={'default': str})


def project_analytics_api(request, pk):
    """API for project analytics."""
    project = get_object_or_404(Project, pk=pk, members__user=request.user, members__is_active=True)
    
    days = int(request.GET.get('days', 30))
    start_date = timezone.now().date() - timedelta(days=days)
    
    tasks = project.tasks.all()
    task_trends = get_task_trends([project], start_date, days)
    completion_trend = get_completion_trend(tasks)
    
    # Burndown data
    burndown = get_burndown_data(project, start_date)
    
    data = {
        'project': {
            'id': project.id,
            'name': project.name,
            'key': project.key,
            'progress': project.progress_percentage,
        },
        'task_trends': task_trends,
        'completion_trend': completion_trend,
        'burndown': burndown,
        'summary': {
            'total_tasks': tasks.count(),
            'completed': tasks.filter(status='done').count(),
            'in_progress': tasks.filter(status='in_progress').count(),
            'overdue': tasks.filter(
                status__in=['backlog', 'todo', 'in_progress', 'in_review'],
                due_date__lt=timezone.now().date()
            ).count(),
        },
    }
    
    return JsonResponse(data)


def get_burndown_data(project, start_date):
    """Generate burndown chart data."""
    from tasks.models import Task
    from django.db.models import Count
    from django.db.models.functions import TruncDate
    
    # Ideal burndown (linear)
    total_tasks = project.tasks.count()
    days = (timezone.now().date() - start_date).days + 1
    ideal_remaining = []
    remaining = total_tasks
    daily_ideal = total_tasks / days if days > 0 else 0
    
    for i in range(days):
        ideal_remaining.append(round(remaining, 1))
        remaining -= daily_ideal
    
    # Actual burndown
    completed_dates = Task.objects.filter(
        project=project,
        status='done',
        completed_at__date__gte=start_date
    ).annotate(
        date=TruncDate('completed_at')
    ).values('date').annotate(count=Count('id')).order_by('date')
    
    completed_dict = {c['date'].isoformat(): c['count'] for c in completed_dates}
    
    actual_remaining = []
    remaining = total_tasks
    current = start_date
    for i in range(days):
        date_str = current.isoformat()
        completed_today = completed_dict.get(date_str, 0)
        remaining -= completed_today
        actual_remaining.append(max(0, remaining))
        current += timedelta(days=1)
    
    labels = [(start_date + timedelta(days=i)).isoformat() for i in range(days)]
    
    return {
        'labels': labels,
        'ideal': ideal_remaining,
        'actual': actual_remaining,
    }


# HTMX Partials
def report_chart_partial(request, pk, chart_name):
    """Render chart partial for HTMX."""
    report = get_object_or_404(Report, pk=pk)
    data = generate_report_data(report)
    chart_data = data.get('charts', {}).get(chart_name, {})
    return render(request, 'analytics/partials/chart.html', {
        'chart_name': chart_name,
        'chart_data': chart_data,
    })


def project_health_card_partial(request, pk):
    """Render project health card for HTMX."""
    project = get_object_or_404(Project, pk=pk, members__user=request.user, members__is_active=True)
    
    tasks = project.tasks.all()
    total = tasks.count()
    completed = tasks.filter(status='done').count()
    overdue = tasks.filter(
        status__in=['backlog', 'todo', 'in_progress', 'in_review'],
        due_date__lt=timezone.now().date()
    ).count()
    
    progress = (completed / total * 100) if total > 0 else 0
    overdue_rate = (overdue / total * 100) if total > 0 else 0
    
    health_score = 100 - overdue_rate * 2 - (100 - progress) * 0.5
    health_score = max(0, min(100, health_score))
    
    if health_score >= 80:
        status = 'healthy'
        status_color = 'green'
    elif health_score >= 60:
        status = 'at_risk'
        status_color = 'yellow'
    else:
        status = 'critical'
        status_color = 'red'
    
    return render(request, 'analytics/partials/project_health_card.html', {
        'project': project,
        'health_score': round(health_score, 1),
        'status': status,
        'status_color': status_color,
        'progress': round(progress, 1),
        'overdue_count': overdue,
    })