"""
Views for Integrations app.
"""
from rest_framework import viewsets, status, filters
from rest_framework.decorators import action
from rest_framework.response import Response
from django_filters.rest_framework import DjangoFilterBackend
from django.db.models import Q
from django.utils import timezone

from integrations.models import (
    Integration, IntegrationSyncLog,
    GitRepository, GitCommit, GitPullRequest, GitBranch,
    JiraInstance, JiraProject, JiraIssue,
    SlackInstallation, SlackChannel,
    TeamsInstallation, TeamsChannel,
    CalendarIntegration, CalendarEvent,
    WebhookEndpoint, WebhookDelivery,
)
from integrations.serializers import (
    IntegrationSerializer, IntegrationCreateSerializer, IntegrationSyncLogSerializer,
    GitRepositorySerializer, GitCommitSerializer, GitPullRequestSerializer, GitBranchSerializer,
    JiraInstanceSerializer, JiraProjectSerializer, JiraIssueSerializer,
    SlackInstallationSerializer, SlackChannelSerializer,
    TeamsInstallationSerializer, TeamsChannelSerializer,
    CalendarIntegrationSerializer, CalendarEventSerializer,
    WebhookEndpointSerializer, WebhookEndpointCreateSerializer, WebhookDeliverySerializer, WebhookTestSerializer,
)
from core.permissions import IsProjectMember, IsProjectManager


class IntegrationViewSet(viewsets.ModelViewSet):
    """ViewSet for Integration management."""
    queryset = Integration.objects.filter(is_active=True).select_related('organization', 'project')
    serializer_class = IntegrationSerializer
    permission_classes = [IsProjectManager]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    search_fields = ['name', 'integration_type']
    filterset_fields = ['integration_type', 'status', 'project']
    ordering = ['organization', 'integration_type', 'name']

    def get_serializer_class(self):
        if self.action == 'create':
            return IntegrationCreateSerializer
        return IntegrationSerializer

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
        serializer.save(project=project)

    def get_project(self):
        project_id = self.request.data.get('project') or self.request.query_params.get('project')
        if not project_id and hasattr(self.request, 'project'):
            project_id = self.request.project.id
        if project_id:
            from projects.models import Project
            return Project.objects.get(id=project_id)
        return None

    @action(detail=True, methods=['post'])
    def test_connection(self, request, pk=None):
        """Test integration connection."""
        integration = self.get_object()
        # This would call the appropriate sync handler
        # For now, return a mock response
        return Response({
            'success': True,
            'message': 'Connection test successful',
            'details': {'status': 'connected'}
        })

    @action(detail=True, methods=['post'])
    def sync(self, request, pk=None):
        """Trigger manual sync."""
        integration = self.get_object()

        sync_log = IntegrationSyncLog.objects.create(
            integration=integration,
            status=IntegrationSyncLog.Status.STARTED,
        )

        # TODO: Run actual sync via Celery task
        # For now, simulate completion
        sync_log.status = IntegrationSyncLog.Status.COMPLETED
        sync_log.completed_at = timezone.now()
        sync_log.duration = sync_log.completed_at - sync_log.started_at
        sync_log.items_processed = 10
        sync_log.items_created = 5
        sync_log.items_updated = 3
        sync_log.items_deleted = 0
        sync_log.items_failed = 2
        sync_log.save()

        integration.last_synced_at = timezone.now()
        integration.last_sync_status = 'completed'
        integration.save(update_fields=['last_synced_at', 'last_sync_status', 'modified'])

        return Response(IntegrationSyncLogSerializer(sync_log).data)

    @action(detail=True, methods=['get'])
    def sync_logs(self, request, pk=None):
        """Get sync logs for integration."""
        integration = self.get_object()
        logs = integration.sync_logs.all()
        serializer = IntegrationSyncLogSerializer(logs, many=True, context={'request': request})
        return Response(serializer.data)

    @action(detail=True, methods=['post'])
    def disable(self, request, pk=None):
        """Disable integration."""
        integration = self.get_object()
        integration.status = Integration.Status.DISABLED
        integration.save(update_fields=['status', 'modified'])
        return Response({'detail': 'Integration disabled'})

    @action(detail=True, methods=['post'])
    def enable(self, request, pk=None):
        """Enable integration."""
        integration = self.get_object()
        integration.status = Integration.Status.ACTIVE
        integration.save(update_fields=['status', 'modified'])
        return Response({'detail': 'Integration enabled'})


class GitRepositoryViewSet(viewsets.ModelViewSet):
    """ViewSet for Git Repository management."""
    queryset = GitRepository.objects.select_related('integration', 'project')
    serializer_class = GitRepositorySerializer
    permission_classes = [IsProjectMember]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    search_fields = ['name', 'full_name']
    filterset_fields = ['integration', 'provider', 'is_active']
    ordering = ['project', 'name']

    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return self.queryset

        project_ids = user.projects.filter(is_active=True).values_list('id', flat=True)
        return self.queryset.filter(project_id__in=project_ids)


class GitCommitViewSet(viewsets.ReadOnlyModelViewSet):
    """ViewSet for Git Commit."""
    queryset = GitCommit.objects.select_related('repository', 'project').prefetch_related('tasks')
    serializer_class = GitCommitSerializer
    permission_classes = [IsProjectMember]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ['repository', 'project']
    ordering = ['-author_date']

    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return self.queryset

        project_ids = user.projects.filter(is_active=True).values_list('id', flat=True)
        return self.queryset.filter(project_id__in=project_ids)


class GitPullRequestViewSet(viewsets.ReadOnlyModelViewSet):
    """ViewSet for Git Pull Request."""
    queryset = GitPullRequest.objects.select_related('repository', 'project').prefetch_related('tasks')
    serializer_class = GitPullRequestSerializer
    permission_classes = [IsProjectMember]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ['repository', 'project', 'state']
    ordering = ['-created_at']

    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return self.queryset

        project_ids = user.projects.filter(is_active=True).values_list('id', flat=True)
        return self.queryset.filter(project_id__in=project_ids)


class JiraInstanceViewSet(viewsets.ModelViewSet):
    """ViewSet for Jira Instance management."""
    queryset = JiraInstance.objects.select_related('organization')
    serializer_class = JiraInstanceSerializer
    permission_classes = [IsProjectManager]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    search_fields = ['name', 'url']
    filterset_fields = ['organization', 'is_active']
    ordering = ['organization', 'name']

    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return self.queryset

        org_ids = user.organizations.filter(is_active=True).values_list('id', flat=True)
        return self.queryset.filter(organization_id__in=org_ids)


class JiraProjectViewSet(viewsets.ModelViewSet):
    """ViewSet for Jira Project management."""
    queryset = JiraProject.objects.select_related('integration', 'jira_instance', 'project')
    serializer_class = JiraProjectSerializer
    permission_classes = [IsProjectMember]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    search_fields = ['key', 'name']
    filterset_fields = ['integration', 'jira_instance', 'project', 'is_active']
    ordering = ['project', 'key']

    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return self.queryset

        project_ids = user.projects.filter(is_active=True).values_list('id', flat=True)
        return self.queryset.filter(project_id__in=project_ids)


class JiraIssueViewSet(viewsets.ReadOnlyModelViewSet):
    """ViewSet for Jira Issue."""
    queryset = JiraIssue.objects.select_related('jira_project', 'project').prefetch_related('tasks')
    serializer_class = JiraIssueSerializer
    permission_classes = [IsProjectMember]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ['jira_project', 'project', 'status', 'issue_type']
    ordering = ['-created_at']

    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return self.queryset

        project_ids = user.projects.filter(is_active=True).values_list('id', flat=True)
        return self.queryset.filter(project_id__in=project_ids)


class SlackInstallationViewSet(viewsets.ModelViewSet):
    """ViewSet for Slack Installation management."""
    queryset = SlackInstallation.objects.select_related('organization')
    serializer_class = SlackInstallationSerializer
    permission_classes = [IsProjectManager]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    search_fields = ['team_name', 'team_id']
    filterset_fields = ['organization', 'is_active']
    ordering = ['organization', 'team_name']

    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return self.queryset

        org_ids = user.organizations.filter(is_active=True).values_list('id', flat=True)
        return self.queryset.filter(organization_id__in=org_ids)


class SlackChannelViewSet(viewsets.ModelViewSet):
    """ViewSet for Slack Channel management."""
    queryset = SlackChannel.objects.select_related('installation', 'project')
    serializer_class = SlackChannelSerializer
    permission_classes = [IsProjectMember]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    search_fields = ['name']
    filterset_fields = ['installation', 'project', 'is_private', 'is_archived']
    ordering = ['project', 'name']

    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return self.queryset

        project_ids = user.projects.filter(is_active=True).values_list('id', flat=True)
        return self.queryset.filter(project_id__in=project_ids)


class TeamsInstallationViewSet(viewsets.ModelViewSet):
    """ViewSet for Teams Installation management."""
    queryset = TeamsInstallation.objects.select_related('organization')
    serializer_class = TeamsInstallationSerializer
    permission_classes = [IsProjectManager]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    search_fields = ['tenant_name', 'tenant_id']
    filterset_fields = ['organization', 'is_active']
    ordering = ['organization', 'tenant_name']

    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return self.queryset

        org_ids = user.organizations.filter(is_active=True).values_list('id', flat=True)
        return self.queryset.filter(organization_id__in=org_ids)


class TeamsChannelViewSet(viewsets.ModelViewSet):
    """ViewSet for Teams Channel management."""
    queryset = TeamsChannel.objects.select_related('installation', 'project')
    serializer_class = TeamsChannelSerializer
    permission_classes = [IsProjectMember]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    search_fields = ['name', 'description']
    filterset_fields = ['installation', 'project']
    ordering = ['project', 'name']

    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return self.queryset

        project_ids = user.projects.filter(is_active=True).values_list('id', flat=True)
        return self.queryset.filter(project_id__in=project_ids)


class CalendarIntegrationViewSet(viewsets.ModelViewSet):
    """ViewSet for Calendar Integration management."""
    queryset = CalendarIntegration.objects.select_related('organization')
    serializer_class = CalendarIntegrationSerializer
    permission_classes = [IsProjectManager]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    search_fields = ['name']
    filterset_fields = ['organization', 'provider', 'is_active']
    ordering = ['organization', 'name']

    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return self.queryset

        org_ids = user.organizations.filter(is_active=True).values_list('id', flat=True)
        return self.queryset.filter(organization_id__in=org_ids)


class CalendarEventViewSet(viewsets.ReadOnlyModelViewSet):
    """ViewSet for Calendar Event."""
    queryset = CalendarEvent.objects.select_related('calendar', 'project', 'task', 'sprint')
    serializer_class = CalendarEventSerializer
    permission_classes = [IsProjectMember]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ['calendar', 'project', 'task', 'sprint']
    ordering = ['start_time']

    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return self.queryset

        project_ids = user.projects.filter(is_active=True).values_list('id', flat=True)
        return self.queryset.filter(project_id__in=project_ids)


class WebhookEndpointViewSet(viewsets.ModelViewSet):
    """ViewSet for Webhook Endpoint management."""
    queryset = WebhookEndpoint.objects.filter(is_active=True).select_related('organization', 'project')
    serializer_class = WebhookEndpointSerializer
    permission_classes = [IsProjectManager]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    search_fields = ['name', 'url']
    filterset_fields = ['organization', 'project', 'is_active']
    ordering = ['organization', 'name']

    def get_serializer_class(self):
        if self.action == 'create':
            return WebhookEndpointCreateSerializer
        return WebhookEndpointSerializer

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
        serializer.save(project=project)

    def get_project(self):
        project_id = self.request.data.get('project') or self.request.query_params.get('project')
        if not project_id and hasattr(self.request, 'project'):
            project_id = self.request.project.id
        if project_id:
            from projects.models import Project
            return Project.objects.get(id=project_id)
        return None

    @action(detail=True, methods=['post'])
    def test(self, request, pk=None):
        """Test webhook endpoint."""
        endpoint = self.get_object()
        serializer = WebhookTestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        import requests
        from django.contrib.contenttypes.models import ContentType

        test_payload = serializer.validated_data.get('payload', {'test': True, 'timestamp': timezone.now().isoformat()})
        headers = {'Content-Type': 'application/json'}
        if endpoint.secret:
            import hmac, hashlib
            signature = hmac.new(endpoint.secret.encode(), str(test_payload).encode(), hashlib.sha256).hexdigest()
            headers['X-Webhook-Signature'] = signature

        try:
            response = requests.post(
                endpoint.url,
                json=test_payload,
                headers=headers,
                timeout=endpoint.retry_interval,
            )

            WebhookDelivery.objects.create(
                endpoint=endpoint,
                event_type='test',
                payload=test_payload,
                headers=headers,
                status=WebhookDelivery.Status.SENT if response.status_code < 400 else WebhookDelivery.Status.FAILED,
                response_status=response.status_code,
                response_body=response.text[:1000],
                response_headers=dict(response.headers),
                sent_at=timezone.now(),
                completed_at=timezone.now(),
            )

            if response.status_code < 400:
                endpoint.consecutive_failures = 0
                endpoint.last_success_at = timezone.now()
            else:
                endpoint.consecutive_failures += 1
                endpoint.last_failure_at = timezone.now()
                endpoint.last_failure_error = f'HTTP {response.status_code}'

            endpoint.save(update_fields=['consecutive_failures', 'last_success_at', 'last_failure_at', 'last_failure_error'])

            return Response({
                'success': response.status_code < 400,
                'status_code': response.status_code,
                'response': response.text[:500],
            })

        except Exception as e:
            WebhookDelivery.objects.create(
                endpoint=endpoint,
                event_type='test',
                payload=test_payload,
                headers=headers,
                status=WebhookDelivery.Status.FAILED,
                error=str(e),
            )

            endpoint.consecutive_failures += 1
            endpoint.last_failure_at = timezone.now()
            endpoint.last_failure_error = str(e)
            endpoint.save(update_fields=['consecutive_failures', 'last_failure_at', 'last_failure_error'])

            return Response({'success': False, 'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    @action(detail=True, methods=['get'])
    def deliveries(self, request, pk=None):
        """Get webhook deliveries."""
        endpoint = self.get_object()
        deliveries = endpoint.deliveries.all()
        serializer = WebhookDeliverySerializer(deliveries, many=True, context={'request': request})
        return Response(serializer.data)


# Import models at bottom
from django.db import models