"""
Views for Dashboards app.
"""
from rest_framework import viewsets, status, filters
from rest_framework.decorators import action
from rest_framework.response import Response
from django_filters.rest_framework import DjangoFilterBackend
from django.db.models import Count, Q
from django.utils import timezone

from dashboards.models import (
    Dashboard, Widget, Report, ReportExecution, Chart,
    DashboardTemplate, SavedFilter
)
from dashboards.serializers import (
    DashboardSerializer, DashboardDetailSerializer, DashboardCreateSerializer,
    WidgetSerializer, WidgetSimpleSerializer,
    ReportSerializer, ReportSimpleSerializer, ReportCreateSerializer,
    ReportExecutionSerializer, ChartSerializer,
    DashboardTemplateSerializer, DashboardTemplateListSerializer,
    SavedFilterSerializer,
)
from core.permissions import IsProjectMember, IsProjectManager


class DashboardViewSet(viewsets.ModelViewSet):
    """ViewSet for Dashboard management."""
    queryset = Dashboard.objects.filter(is_active=True).select_related('owner', 'project').prefetch_related('shared_with', 'shared_with_teams')
    serializer_class = DashboardSerializer
    permission_classes = [IsProjectMember]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    search_fields = ['name', 'description']
    filterset_fields = ['dashboard_type', 'project', 'is_public', 'is_default']
    ordering_fields = ['name', 'created', 'modified']
    ordering = ['-modified']

    def get_serializer_class(self):
        if self.action == 'create':
            return DashboardCreateSerializer
        elif self.action == 'retrieve':
            return DashboardDetailSerializer
        return DashboardSerializer

    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return self.queryset

        # Dashboards user owns, is shared with, or is public in their projects
        project_ids = user.projects.filter(is_active=True).values_list('id', flat=True)
        org_ids = user.organizations.filter(is_active=True).values_list('id', flat=True)

        return self.queryset.filter(
            Q(owner=user) |
            Q(shared_with=user) |
            Q(shared_with_teams__members=user) |
            (Q(is_public=True) & (Q(project_id__in=project_ids) | Q(project__isnull=True)))
        ).distinct()

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context['project'] = getattr(self.request, 'project', None)
        return context

    def perform_create(self, serializer):
        project = self.get_project()
        serializer.save(owner=self.request.user, project=project)

    def get_project(self):
        project_id = self.request.data.get('project') or self.request.query_params.get('project')
        if not project_id and hasattr(self.request, 'project'):
            project_id = self.request.project.id
        if project_id:
            from projects.models import Project
            return Project.objects.get(id=project_id)
        return None

    @action(detail=True, methods=['post'])
    def add_widget(self, request, pk=None):
        """Add widget to dashboard."""
        dashboard = self.get_object()
        serializer = WidgetSerializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        serializer.save(dashboard=dashboard)
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['post'])
    def update_layout(self, request, pk=None):
        """Update dashboard layout."""
        dashboard = self.get_object()
        layout = request.data.get('layout')
        widgets = request.data.get('widgets', [])

        if layout:
            dashboard.layout = layout
            dashboard.save(update_fields=['layout', 'modified'])

        # Update widget positions
        for widget_data in widgets:
            widget_id = widget_data.get('id')
            if widget_id:
                Widget.objects.filter(id=widget_id, dashboard=dashboard).update(
                    x=widget_data.get('x', 0),
                    y=widget_data.get('y', 0),
                    width=widget_data.get('width', 4),
                    height=widget_data.get('height', 3),
                )

        return Response({'detail': 'Layout updated'})

    @action(detail=True, methods=['post'])
    def share(self, request, pk=None):
        """Share dashboard with users/teams."""
        dashboard = self.get_object()
        user_ids = request.data.get('user_ids', [])
        team_ids = request.data.get('team_ids', [])

        if user_ids:
            from accounts.models import User
            users = User.objects.filter(id__in=user_ids)
            dashboard.shared_with.add(*users)

        if team_ids:
            from accounts.models import Team
            teams = Team.objects.filter(id__in=team_ids)
            dashboard.shared_with_teams.add(*teams)

        return Response({'detail': 'Dashboard shared'})

    @action(detail=True, methods=['post'])
    def unshare(self, request, pk=None):
        """Remove sharing."""
        dashboard = self.get_object()
        user_ids = request.data.get('user_ids', [])
        team_ids = request.data.get('team_ids', [])

        if user_ids:
            dashboard.shared_with.remove(*user_ids)
        if team_ids:
            dashboard.shared_with_teams.remove(*team_ids)

        return Response({'detail': 'Sharing removed'})

    @action(detail=True, methods=['post'])
    def duplicate(self, request, pk=None):
        """Duplicate dashboard."""
        dashboard = self.get_object()
        new_dashboard = Dashboard.objects.create(
            name=f'{dashboard.name} (Copy)',
            description=dashboard.description,
            dashboard_type=dashboard.dashboard_type,
            layout=dashboard.layout,
            columns=dashboard.columns,
            row_height=dashboard.row_height,
            owner=request.user,
            project=dashboard.project,
        )

        # Copy widgets
        for widget in dashboard.widgets.all():
            Widget.objects.create(
                dashboard=new_dashboard,
                widget_type=widget.widget_type,
                title=widget.title,
                description=widget.description,
                data_source=widget.data_source,
                query_config=widget.query_config,
                visualization_config=widget.visualization_config,
                x=widget.x,
                y=widget.y,
                width=widget.width,
                height=widget.height,
                auto_refresh=widget.auto_refresh,
                refresh_interval=widget.refresh_interval,
                owner=request.user,
                project=dashboard.project,
            )

        serializer = DashboardSerializer(new_dashboard, context={'request': request})
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    @action(detail=False, methods=['get'])
    def templates(self, request):
        """Get dashboard templates."""
        templates = DashboardTemplate.objects.filter(is_active=True)
        if not request.user.is_superuser:
            org_ids = request.user.organizations.filter(is_active=True).values_list('id', flat=True)
            templates = templates.filter(Q(organization__in=org_ids) | Q(is_system=True))

        serializer = DashboardTemplateListSerializer(templates, many=True, context={'request': request})
        return Response(serializer.data)

    @action(detail=False, methods=['post'])
    def from_template(self, request):
        """Create dashboard from template."""
        template_id = request.data.get('template_id')
        project_id = request.data.get('project_id')

        try:
            template = DashboardTemplate.objects.get(id=template_id, is_active=True)
        except DashboardTemplate.DoesNotExist:
            return Response({'detail': 'Template not found'}, status=status.HTTP_404_NOT_FOUND)

        project = None
        if project_id:
            from projects.models import Project
            try:
                project = Project.objects.get(id=project_id, members=request.user, is_active=True)
            except Project.DoesNotExist:
                return Response({'detail': 'Project not found'}, status=status.HTTP_404_NOT_FOUND)

        dashboard = Dashboard.objects.create(
            name=template.name,
            description=template.description,
            dashboard_type=Dashboard.Type.PROJECT if project else Dashboard.Type.PERSONAL,
            layout=template.dashboard_config.get('layout', {}),
            columns=template.dashboard_config.get('columns', 12),
            row_height=template.dashboard_config.get('row_height', 100),
            owner=request.user,
            project=project,
        )

        # Create widgets from template
        for widget_config in template.widget_configs:
            Widget.objects.create(
                dashboard=dashboard,
                widget_type=widget_config['widget_type'],
                title=widget_config['title'],
                description=widget_config.get('description', ''),
                data_source=widget_config.get('data_source', ''),
                query_config=widget_config.get('query_config', {}),
                visualization_config=widget_config.get('visualization_config', {}),
                x=widget_config.get('x', 0),
                y=widget_config.get('y', 0),
                width=widget_config.get('width', 4),
                height=widget_config.get('height', 3),
                auto_refresh=widget_config.get('auto_refresh', False),
                refresh_interval=widget_config.get('refresh_interval', 300),
                owner=request.user,
                project=project,
            )

        serializer = DashboardSerializer(dashboard, context={'request': request})
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class WidgetViewSet(viewsets.ModelViewSet):
    """ViewSet for Widget management."""
    queryset = Widget.objects.select_related('dashboard', 'project', 'owner')
    serializer_class = WidgetSerializer
    permission_classes = [IsProjectMember]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ['dashboard', 'widget_type', 'project']
    ordering = ['dashboard', 'y', 'x']

    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return self.queryset

        dashboard_ids = Dashboard.objects.filter(
            Q(owner=user) | Q(shared_with=user) | Q(is_public=True, project__members=user)
        ).distinct().values_list('id', flat=True)

        return self.queryset.filter(dashboard_id__in=dashboard_ids)

    @action(detail=True, methods=['post'])
    def refresh(self, request, pk=None):
        """Manually refresh widget data."""
        widget = self.get_object()
        data = self._fetch_widget_data(widget)
        widget.cached_data = data
        widget.cached_at = timezone.now()
        widget.save(update_fields=['cached_data', 'cached_at', 'modified'])
        return Response({'data': data, 'refreshed_at': widget.cached_at})

    def _fetch_widget_data(self, widget):
        """Fetch data for widget based on type and config."""
        # This would be implemented with actual data fetching logic
        # For now, return mock data structure
        return {
            'labels': [],
            'datasets': [],
            'meta': {
                'widget_type': widget.widget_type,
                'data_source': widget.data_source,
            }
        }

    @action(detail=True, methods=['post'])
    def duplicate(self, request, pk=None):
        """Duplicate widget to another dashboard."""
        widget = self.get_object()
        target_dashboard_id = request.data.get('dashboard_id')

        try:
            target_dashboard = Dashboard.objects.get(id=target_dashboard_id)
        except Dashboard.DoesNotExist:
            return Response({'detail': 'Target dashboard not found'}, status=status.HTTP_404_NOT_FOUND)

        # Check permission
        if not (target_dashboard.owner == request.user or target_dashboard.shared_with.filter(id=request.user.id).exists()):
            return Response({'detail': 'Permission denied'}, status=status.HTTP_403_FORBIDDEN)

        new_widget = Widget.objects.create(
            dashboard=target_dashboard,
            widget_type=widget.widget_type,
            title=widget.title,
            description=widget.description,
            data_source=widget.data_source,
            query_config=widget.query_config,
            visualization_config=widget.visualization_config,
            x=widget.x,
            y=widget.y,
            width=widget.width,
            height=widget.height,
            auto_refresh=widget.auto_refresh,
            refresh_interval=widget.refresh_interval,
            owner=request.user,
            project=target_dashboard.project,
        )

        serializer = WidgetSerializer(new_widget, context={'request': request})
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class ReportViewSet(viewsets.ModelViewSet):
    """ViewSet for Report management."""
    queryset = Report.objects.filter(is_active=True).select_related('owner', 'organization', 'project')
    serializer_class = ReportSerializer
    permission_classes = [IsProjectManager]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    search_fields = ['name', 'description']
    filterset_fields = ['report_type', 'project', 'is_scheduled']
    ordering_fields = ['name', 'created', 'last_generated']
    ordering = ['-modified']

    def get_serializer_class(self):
        if self.action == 'create':
            return ReportCreateSerializer
        return ReportSerializer

    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return self.queryset

        org_ids = user.organizations.filter(is_active=True).values_list('id', flat=True)
        return self.queryset.filter(organization_id__in=org_ids)

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context['project'] = getattr(self.request, 'project', None)
        return context

    def perform_create(self, serializer):
        project = self.get_project()
        serializer.save(owner=self.request.user, project=project)

    def get_project(self):
        project_id = self.request.data.get('project') or self.request.query_params.get('project')
        if not project_id and hasattr(self.request, 'project'):
            project_id = self.request.project.id
        if project_id:
            from projects.models import Project
            return Project.objects.get(id=project_id)
        return None

    @action(detail=True, methods=['post'])
    def generate(self, request, pk=None):
        """Generate report immediately."""
        report = self.get_object()
        format = request.data.get('format', report.default_format)
        parameters = request.data.get('parameters', {})

        execution = ReportExecution.objects.create(
            report=report,
            triggered_by=request.user,
            format=format,
            parameters=parameters,
            status=ReportExecution.Status.RUNNING,
            started_at=timezone.now(),
        )

        # TODO: Actual report generation would happen here (async via Celery)
        # For now, simulate completion
        execution.status = ReportExecution.Status.COMPLETED
        execution.completed_at = timezone.now()
        execution.duration = execution.completed_at - execution.started_at
        execution.save()

        report.last_generated = timezone.now()
        report.save(update_fields=['last_generated'])

        serializer = ReportExecutionSerializer(execution, context={'request': request})
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['get'])
    def executions(self, request, pk=None):
        """Get report execution history."""
        report = self.get_object()
        executions = report.executions.all()
        serializer = ReportExecutionSerializer(executions, many=True, context={'request': request})
        return Response(serializer.data)

    @action(detail=False, methods=['get'])
    def scheduled(self, request):
        """Get scheduled reports due for generation."""
        reports = self.get_queryset().filter(
            is_scheduled=True,
            next_generation__lte=timezone.now()
        )
        serializer = ReportSimpleSerializer(reports, many=True, context={'request': request})
        return Response(serializer.data)


class ReportExecutionViewSet(viewsets.ReadOnlyModelViewSet):
    """ViewSet for Report Execution."""
    queryset = ReportExecution.objects.select_related('report', 'triggered_by')
    serializer_class = ReportExecutionSerializer
    permission_classes = [IsProjectManager]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ['report', 'status', 'format']
    ordering = ['-created']

    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return self.queryset

        org_ids = user.organizations.filter(is_active=True).values_list('id', flat=True)
        return self.queryset.filter(report__organization_id__in=org_ids)


class ChartViewSet(viewsets.ModelViewSet):
    """ViewSet for Chart management."""
    queryset = Chart.objects.select_related('owner', 'organization', 'project')
    serializer_class = ChartSerializer
    permission_classes = [IsProjectMember]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    search_fields = ['name', 'description']
    filterset_fields = ['chart_type', 'data_source', 'project', 'is_public']
    ordering = ['-modified']

    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return self.queryset

        org_ids = user.organizations.filter(is_active=True).values_list('id', flat=True)
        return self.queryset.filter(
            Q(organization_id__in=org_ids) & (Q(owner=user) | Q(is_public=True))
        )


class DashboardTemplateViewSet(viewsets.ReadOnlyModelViewSet):
    """ViewSet for Dashboard Templates."""
    queryset = DashboardTemplate.objects.filter(is_active=True).select_related('owner', 'organization')
    serializer_class = DashboardTemplateSerializer
    permission_classes = [IsProjectMember]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    search_fields = ['name', 'description']
    filterset_fields = ['category', 'is_system']
    ordering = ['category', 'name']

    def get_serializer_class(self):
        if self.action == 'list':
            return DashboardTemplateListSerializer
        return DashboardTemplateSerializer

    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return self.queryset

        org_ids = user.organizations.filter(is_active=True).values_list('id', flat=True)
        return self.queryset.filter(Q(organization_id__in=org_ids) | Q(is_system=True))


class SavedFilterViewSet(viewsets.ModelViewSet):
    """ViewSet for Saved Filters."""
    queryset = SavedFilter.objects.select_related('owner', 'organization', 'project')
    serializer_class = SavedFilterSerializer
    permission_classes = [IsProjectMember]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    search_fields = ['name', 'description']
    filterset_fields = ['context', 'project', 'is_default', 'is_shared']
    ordering = ['context', 'name']

    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return self.queryset

        org_ids = user.organizations.filter(is_active=True).values_list('id', flat=True)
        project_ids = user.projects.filter(is_active=True).values_list('id', flat=True)

        return self.queryset.filter(
            Q(owner=user) | Q(is_shared=True, project_id__in=project_ids) | Q(organization_id__in=org_ids, project__isnull=True)
        ).distinct()

    def perform_create(self, serializer):
        project = self.get_project()
        serializer.save(owner=self.request.user, project=project)

    def get_project(self):
        project_id = self.request.data.get('project') or self.request.query_params.get('project')
        if not project_id and hasattr(self.request, 'project'):
            project_id = self.request.project.id
        if project_id:
            from projects.models import Project
            return Project.objects.get(id=project_id)
        return None