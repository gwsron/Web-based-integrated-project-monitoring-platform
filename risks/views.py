"""
Views for Risks app.
"""
from rest_framework import viewsets, status, filters
from rest_framework.decorators import action
from rest_framework.response import Response
from django_filters.rest_framework import DjangoFilterBackend
from django.db.models import Q, Count
from django.utils import timezone

from risks.models import (
    RiskCategory, Risk, RiskMitigation, Issue, RAIDLog,
    RiskAssessment, RiskRegister
)
from risks.serializers import (
    RiskCategorySerializer,
    RiskSerializer, RiskSimpleSerializer,
    RiskMitigationSerializer,
    IssueSerializer, IssueSimpleSerializer,
    RAIDLogSerializer, RAIDLogSimpleSerializer,
    RiskAssessmentSerializer, RiskRegisterSerializer,
    RiskMatrixSerializer, RiskBurndownSerializer,
)
from core.permissions import IsProjectMember, IsProjectManager


class RiskCategoryViewSet(viewsets.ModelViewSet):
    """ViewSet for Risk Category management."""
    queryset = RiskCategory.objects.select_related('organization')
    serializer_class = RiskCategorySerializer
    permission_classes = [IsProjectManager]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    search_fields = ['name', 'code', 'description']
    filterset_fields = ['organization', 'is_active']
    ordering = ['organization', 'order', 'name']

    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return self.queryset

        org_ids = user.organizations.filter(is_active=True).values_list('id', flat=True)
        return self.queryset.filter(organization_id__in=org_ids)


class RiskViewSet(viewsets.ModelViewSet):
    """ViewSet for Risk management."""
    queryset = Risk.objects.filter(is_active=True).select_related(
        'project', 'category', 'owner', 'created_by', 'updated_by'
    ).prefetch_related('mitigations', 'related_tasks', 'related_risks')
    serializer_class = RiskSerializer
    permission_classes = [IsProjectMember]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    search_fields = ['title', 'description', 'tags']
    filterset_fields = ['project', 'category', 'status', 'owner', 'priority']
    ordering_fields = ['risk_score', 'priority', 'impact', 'likelihood', 'created', 'target_resolution_date']
    ordering = ['-risk_score', '-priority', 'title']

    def get_serializer_class(self):
        if self.action == 'list':
            return RiskSimpleSerializer
        return RiskSerializer

    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return self.queryset

        project_ids = user.projects.filter(is_active=True).values_list('id', flat=True)
        return self.queryset.filter(project_id__in=project_ids)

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
    def add_mitigation(self, request, pk=None):
        """Add mitigation to risk."""
        risk = self.get_object()
        serializer = RiskMitigationSerializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        serializer.save(risk=risk, project=risk.project)
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['post'])
    def assess(self, request, pk=None):
        """Assess risk (update impact/likelihood)."""
        risk = self.get_object()
        impact = request.data.get('impact')
        likelihood = request.data.get('likelihood')

        if impact is not None:
            risk.impact = impact
        if likelihood is not None:
            risk.likelihood = likelihood

        risk.risk_score = risk.impact * risk.likelihood
        risk.status = Risk.Status.ASSESSED
        risk.save(update_fields=['impact', 'likelihood', 'risk_score', 'status', 'modified'])

        return Response(RiskSerializer(risk, context={'request': request}).data)

    @action(detail=True, methods=['post'])
    def accept(self, request, pk=None):
        """Accept risk."""
        risk = self.get_object()
        risk.status = Risk.Status.ACCEPTED
        risk.actual_resolution_date = timezone.now().date()
        risk.save(update_fields=['status', 'actual_resolution_date', 'modified'])
        return Response(RiskSerializer(risk, context={'request': request}).data)

    @action(detail=True, methods=['post'])
    def close(self, request, pk=None):
        """Close risk."""
        risk = self.get_object()
        risk.status = Risk.Status.CLOSED
        risk.actual_resolution_date = timezone.now().date()
        risk.save(update_fields=['status', 'actual_resolution_date', 'modified'])
        return Response(RiskSerializer(risk, context={'request': request}).data)

    @action(detail=False, methods=['get'])
    def matrix(self, request):
        """Get risk matrix (impact vs likelihood)."""
        project_id = request.query_params.get('project_id')
        if not project_id and hasattr(request, 'project'):
            project_id = request.project.id

        if not project_id:
            return Response({'detail': 'project_id required'}, status=status.HTTP_400_BAD_REQUEST)

        risks = self.get_queryset().filter(project_id=project_id)

        # Build matrix
        matrix = {}
        for impact in range(1, 6):
            matrix[impact] = {}
            for likelihood in range(1, 6):
                count = risks.filter(impact=impact, likelihood=likelihood).count()
                matrix[impact][likelihood] = count

        # Count by level
        by_level = {}
        for risk in risks:
            level = risk.risk_level
            by_level[level] = by_level.get(level, 0) + 1

        data = {
            'matrix': matrix,
            'total_risks': risks.count(),
            'by_level': by_level,
        }

        serializer = RiskMatrixSerializer(data)
        return Response(serializer.data)

    @action(detail=False, methods=['get'])
    def burndown(self, request):
        """Get risk burndown data."""
        project_id = request.query_params.get('project_id')
        if not project_id and hasattr(request, 'project'):
            project_id = request.project.id

        if not project_id:
            return Response({'detail': 'project_id required'}, status=status.HTTP_400_BAD_REQUEST)

        risks = self.get_queryset().filter(project_id=project_id)

        # Get last 30 days
        from datetime import timedelta
        end_date = timezone.now().date()
        start_date = end_date - timedelta(days=30)

        burndown = []
        current = start_date
        while current <= end_date:
            open_risks = risks.filter(
                Q(identified_date__lte=current) &
                (Q(status__in=[Risk.Status.IDENTIFIED, Risk.Status.ASSESSED, Risk.Status.MITIGATING, Risk.Status.MONITORING]) |
                 Q(actual_resolution_date__gte=current))
            ).count()

            high = risks.filter(
                Q(identified_date__lte=current) &
                (Q(status__in=[Risk.Status.IDENTIFIED, Risk.Status.ASSESSED, Risk.Status.MITIGATING, Risk.Status.MONITORING]) |
                 Q(actual_resolution_date__gte=current)) &
                Q(risk_score__gte=15)
            ).count()

            medium = risks.filter(
                Q(identified_date__lte=current) &
                (Q(status__in=[Risk.Status.IDENTIFIED, Risk.Status.ASSESSED, Risk.Status.MITIGATING, Risk.Status.MONITORING]) |
                 Q(actual_resolution_date__gte=current)) &
                Q(risk_score__gte=10, risk_score__lt=15)
            ).count()

            low = risks.filter(
                Q(identified_date__lte=current) &
                (Q(status__in=[Risk.Status.IDENTIFIED, Risk.Status.ASSESSED, Risk.Status.MITIGATING, Risk.Status.MONITORING]) |
                 Q(actual_resolution_date__gte=current)) &
                Q(risk_score__lt=10)
            ).count()

            burndown.append({
                'date': current,
                'open_risks': open_risks,
                'high_risks': high,
                'medium_risks': medium,
                'low_risks': low,
            })

            current += timedelta(days=1)

        serializer = RiskBurndownSerializer(burndown, many=True)
        return Response(serializer.data)


class RiskMitigationViewSet(viewsets.ModelViewSet):
    """ViewSet for Risk Mitigation management."""
    queryset = RiskMitigation.objects.select_related('risk', 'owner', 'related_task', 'project')
    serializer_class = RiskMitigationSerializer
    permission_classes = [IsProjectMember]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ['risk', 'status', 'action_type', 'owner']
    ordering = ['risk', '-created']

    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return self.queryset

        project_ids = user.projects.filter(is_active=True).values_list('id', flat=True)
        return self.queryset.filter(project_id__in=project_ids)


class IssueViewSet(viewsets.ModelViewSet):
    """ViewSet for Issue management."""
    queryset = Issue.objects.filter(is_active=True).select_related(
        'project', 'assignee', 'reporter', 'escalated_to', 'created_by', 'updated_by'
    ).prefetch_related('related_tasks', 'related_risks', 'blocked_tasks')
    serializer_class = IssueSerializer
    permission_classes = [IsProjectMember]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    search_fields = ['title', 'description', 'root_cause', 'tags']
    filterset_fields = ['project', 'issue_type', 'severity', 'status', 'assignee', 'escalated']
    ordering_fields = ['severity', 'priority', 'reported_date', 'target_resolution_date']
    ordering = ['project', '-severity', '-priority', '-reported_date']

    def get_serializer_class(self):
        if self.action == 'list':
            return IssueSimpleSerializer
        return IssueSerializer

    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return self.queryset

        project_ids = user.projects.filter(is_active=True).values_list('id', flat=True)
        return self.queryset.filter(project_id__in=project_ids)

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context['project'] = getattr(self.request, 'project', None)
        return context

    def perform_create(self, serializer):
        project = self.get_project()
        serializer.save(project=project, reporter=self.request.user)

    def get_project(self):
        project_id = self.request.data.get('project') or self.request.query_params.get('project')
        if not project_id and hasattr(self.request, 'project'):
            project_id = self.request.project.id
        if project_id:
            from projects.models import Project
            return Project.objects.get(id=project_id)
        return None

    @action(detail=True, methods=['post'])
    def assign(self, request, pk=None):
        """Assign issue to user."""
        issue = self.get_object()
        user_id = request.data.get('user_id')

        if user_id:
            from accounts.models import User
            try:
                user = User.objects.get(id=user_id)
                if not issue.project.members.filter(id=user.id).exists():
                    return Response({'detail': 'User is not a member of this project'}, status=status.HTTP_400_BAD_REQUEST)
                issue.assignee = user
            except User.DoesNotExist:
                return Response({'detail': 'User not found'}, status=status.HTTP_404_NOT_FOUND)
        else:
            issue.assignee = None

        issue.save(update_fields=['assignee', 'modified'])
        return Response(IssueSerializer(issue, context={'request': request}).data)

    @action(detail=True, methods=['post'])
    def escalate(self, request, pk=None):
        """Escalate issue."""
        issue = self.get_object()
        escalated_to_id = request.data.get('escalated_to_id')

        if not escalated_to_id:
            return Response({'detail': 'escalated_to_id required'}, status=status.HTTP_400_BAD_REQUEST)

        from accounts.models import User
        try:
            escalated_to = User.objects.get(id=escalated_to_id)
        except User.DoesNotExist:
            return Response({'detail': 'User not found'}, status=status.HTTP_404_NOT_FOUND)

        issue.escalated = True
        issue.escalated_at = timezone.now()
        issue.escalated_to = escalated_to
        issue.status = Issue.Status.ESCALATED
        issue.save(update_fields=['escalated', 'escalated_at', 'escalated_to', 'status', 'modified'])

        return Response(IssueSerializer(issue, context={'request': request}).data)

    @action(detail=True, methods=['post'])
    def resolve(self, request, pk=None):
        """Resolve issue."""
        issue = self.get_object()
        resolution = request.data.get('resolution', '')
        resolution_type = request.data.get('resolution_type', 'fixed')

        issue.status = Issue.Status.RESOLVED
        issue.resolution = resolution
        issue.resolution_type = resolution_type
        issue.resolved_date = timezone.now()
        issue.save(update_fields=['status', 'resolution', 'resolution_type', 'resolved_date', 'modified'])

        return Response(IssueSerializer(issue, context={'request': request}).data)

    @action(detail=True, methods=['post'])
    def close(self, request, pk=None):
        """Close issue."""
        issue = self.get_object()
        issue.status = Issue.Status.CLOSED
        issue.closed_date = timezone.now()
        issue.save(update_fields=['status', 'closed_date', 'modified'])
        return Response(IssueSerializer(issue, context={'request': request}).data)

    @action(detail=True, methods=['post'])
    def reopen(self, request, pk=None):
        """Reopen issue."""
        issue = self.get_object()
        issue.status = Issue.Status.REOPENED
        issue.resolved_date = None
        issue.closed_date = None
        issue.save(update_fields=['status', 'resolved_date', 'closed_date', 'modified'])
        return Response(IssueSerializer(issue, context={'request': request}).data)


class RAIDLogViewSet(viewsets.ModelViewSet):
    """ViewSet for RAID Log management."""
    queryset = RAIDLog.objects.select_related('project', 'owner', 'related_risk', 'related_issue', 'related_task')
    serializer_class = RAIDLogSerializer
    permission_classes = [IsProjectMember]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    search_fields = ['title', 'description', 'depends_on']
    filterset_fields = ['project', 'entry_type', 'status', 'owner', 'priority']
    ordering_fields = ['priority', 'entry_type', 'identified_date', 'target_date']
    ordering = ['project', '-priority', 'entry_type', 'title']

    def get_serializer_class(self):
        if self.action == 'list':
            return RAIDLogSimpleSerializer
        return RAIDLogSerializer

    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return self.queryset

        project_ids = user.projects.filter(is_active=True).values_list('id', flat=True)
        return self.queryset.filter(project_id__in=project_ids)

    @action(detail=False, methods=['get'])
    def by_type(self, request):
        """Get RAID log entries grouped by type."""
        project_id = request.query_params.get('project_id')
        if not project_id and hasattr(request, 'project'):
            project_id = request.project.id

        if not project_id:
            return Response({'detail': 'project_id required'}, status=status.HTTP_400_BAD_REQUEST)

        entries = self.get_queryset().filter(project_id=project_id)
        grouped = {}

        for entry in entries:
            etype = entry.entry_type
            if etype not in grouped:
                grouped[etype] = []
            grouped[etype].append(RAIDLogSimpleSerializer(entry, context={'request': request}).data)

        return Response(grouped)

    @action(detail=False, methods=['get'])
    def summary(self, request):
        """Get RAID log summary."""
        project_id = request.query_params.get('project_id')
        if not project_id and hasattr(request, 'project'):
            project_id = request.project.id

        if not project_id:
            return Response({'detail': 'project_id required'}, status=status.HTTP_400_BAD_REQUEST)

        entries = self.get_queryset().filter(project_id=project_id)

        summary = {
            'total': entries.count(),
            'by_type': {},
            'by_status': {},
            'open_risks': 0,
            'open_issues': 0,
            'open_dependencies': 0,
        }

        for entry in entries:
            etype = entry.get_entry_type_display()
            summary['by_type'][etype] = summary['by_type'].get(etype, 0) + 1

            status = entry.get_status_display()
            summary['by_status'][status] = summary['by_status'].get(status, 0) + 1

            if entry.entry_type == RAIDLog.EntryType.RISK and entry.status == RAIDLog.Status.OPEN:
                summary['open_risks'] += 1
            elif entry.entry_type == RAIDLog.EntryType.ISSUE and entry.status == RAIDLog.Status.OPEN:
                summary['open_issues'] += 1
            elif entry.entry_type == RAIDLog.EntryType.DEPENDENCY and entry.status == RAIDLog.Status.OPEN:
                summary['open_dependencies'] += 1

        return Response(summary)


class RiskAssessmentViewSet(viewsets.ModelViewSet):
    """ViewSet for Risk Assessment management."""
    queryset = RiskAssessment.objects.select_related('project', 'facilitator').prefetch_related('participants')
    serializer_class = RiskAssessmentSerializer
    permission_classes = [IsProjectManager]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ['project']
    ordering = ['project', '-assessment_date']

    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return self.queryset

        project_ids = user.projects.filter(is_active=True).values_list('id', flat=True)
        return self.queryset.filter(project_id__in=project_ids)


class RiskRegisterViewSet(viewsets.ModelViewSet):
    """ViewSet for Risk Register management."""
    queryset = RiskRegister.objects.select_related('project')
    serializer_class = RiskRegisterSerializer
    permission_classes = [IsProjectManager]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ['project', 'is_default']
    ordering = ['project', 'name']

    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return self.queryset

        project_ids = user.projects.filter(is_active=True).values_list('id', flat=True)
        return self.queryset.filter(project_id__in=project_ids)

    @action(detail=True, methods=['get'])
    def data(self, request, pk=None):
        """Get risk register data with filters applied."""
        register = self.get_object()
        risks = Risk.objects.filter(project=register.project, is_active=True)

        # Apply filters
        if register.filter_status:
            risks = risks.filter(status__in=register.filter_status)
        if register.filter_category:
            risks = risks.filter(category_id__in=register.filter_category)
        if register.filter_owner:
            risks = risks.filter(owner_id__in=register.filter_owner)
        if register.filter_risk_level:
            # This would need custom logic
            pass

        # Sort
        order = '-' if register.sort_order == 'desc' else ''
        risks = risks.order_by(f'{order}{register.sort_by}')

        serializer = RiskSimpleSerializer(risks, many=True, context={'request': request})
        return Response(serializer.data)