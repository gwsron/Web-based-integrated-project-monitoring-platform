"""
Views for Resources app.
"""
from rest_framework import viewsets, status, filters
from rest_framework.decorators import action
from rest_framework.response import Response
from django_filters.rest_framework import DjangoFilterBackend
from django.db.models import Q, Sum, Count, Avg
from django.utils import timezone

from resources.models import (
    Resource, Capacity, Allocation, Timesheet, TimesheetEntry,
    Holiday, WorkLog, ResourceRequest
)
from resources.serializers import (
    ResourceSerializer, ResourceSimpleSerializer,
    CapacitySerializer,
    AllocationSerializer, AllocationSimpleSerializer, AllocationCreateSerializer,
    TimesheetSerializer, TimesheetCreateSerializer, TimesheetSubmitSerializer, TimesheetApprovalSerializer,
    HolidaySerializer,
    WorkLogSerializer, WorkLogTimerSerializer,
    ResourceRequestSerializer, ResourceRequestCreateSerializer,
    UtilizationSummarySerializer, TeamUtilizationSerializer,
)
from core.permissions import IsProjectMember, IsProjectManager


class ResourceViewSet(viewsets.ModelViewSet):
    """ViewSet for Resource management."""
    queryset = Resource.objects.select_related('user', 'manager', 'organization').prefetch_related('skills')
    serializer_class = ResourceSerializer
    permission_classes = [IsProjectMember]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    search_fields = ['name', 'email', 'role', 'department', 'skills']
    filterset_fields = ['resource_type', 'is_active', 'organization']
    ordering_fields = ['name', 'role', 'created']
    ordering = ['name']

    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return self.queryset

        org_ids = user.organizations.filter(is_active=True).values_list('id', flat=True)
        return self.queryset.filter(organization_id__in=org_ids)

    @action(detail=True, methods=['get'])
    def allocations(self, request, pk=None):
        """Get resource allocations."""
        resource = self.get_object()
        allocations = resource.allocations.select_related('project').order_by('-start_date')
        serializer = AllocationSimpleSerializer(allocations, many=True, context={'request': request})
        return Response(serializer.data)

    @action(detail=True, methods=['get'])
    def capacity(self, request, pk=None):
        """Get resource capacity."""
        resource = self.get_object()
        capacities = resource.capacities.order_by('-start_date')
        serializer = CapacitySerializer(capacities, many=True, context={'request': request})
        return Response(serializer.data)

    @action(detail=True, methods=['get'])
    def timesheets(self, request, pk=None):
        """Get resource timesheets."""
        resource = self.get_object()
        timesheets = resource.timesheets.select_related('project').order_by('-period_start')
        serializer = TimesheetSerializer(timesheets, many=True, context={'request': request})
        return Response(serializer.data)

    @action(detail=True, methods=['get'])
    def utilization(self, request, pk=None):
        """Get resource utilization for a period."""
        resource = self.get_object()
        period_start = request.query_params.get('period_start')
        period_end = request.query_params.get('period_end')

        if not period_start or not period_end:
            return Response({'detail': 'period_start and period_end required'}, status=status.HTTP_400_BAD_REQUEST)

        period_start = timezone.datetime.strptime(period_start, '%Y-%m-%d').date()
        period_end = timezone.datetime.strptime(period_end, '%Y-%m-%d').date()

        # Calculate capacity
        capacity = Capacity.objects.filter(
            resource=resource,
            start_date__lte=period_end,
            end_date__gte=period_start
        ).first()

        total_capacity = 0
        if capacity:
            current = max(capacity.start_date, period_start)
            end = min(capacity.end_date, period_end)
            while current <= end:
                total_capacity += float(capacity.get_capacity_for_date(current))
                current += timezone.timedelta(days=1)

        # Calculate allocated hours
        allocations = resource.allocations.filter(
            status=Allocation.Status.ACTIVE,
            start_date__lte=period_end,
            end_date__gte=period_start
        )
        allocated_hours = sum(
            float(a.get_allocated_hours(max(a.start_date, period_start), min(a.end_date, period_end)))
            for a in allocations
        )

        # Calculate logged hours
        logged_hours = TimesheetEntry.objects.filter(
            timesheet__resource=resource,
            date__gte=period_start,
            date__lte=period_end
        ).aggregate(total=Sum('hours'))['total'] or 0

        utilization = (float(logged_hours) / total_capacity * 100) if total_capacity > 0 else 0

        data = {
            'resource': ResourceSimpleSerializer(resource, context={'request': request}).data,
            'period_start': period_start,
            'period_end': period_end,
            'total_capacity_hours': round(total_capacity, 1),
            'allocated_hours': round(allocated_hours, 1),
            'logged_hours': float(logged_hours),
            'utilization_percentage': round(utilization, 1),
            'overallocation': allocated_hours > total_capacity,
            'allocations': AllocationSimpleSerializer(allocations, many=True, context={'request': request}).data,
        }

        serializer = UtilizationSummarySerializer(data)
        return Response(serializer.data)


class CapacityViewSet(viewsets.ModelViewSet):
    """ViewSet for Capacity management."""
    queryset = Capacity.objects.select_related('resource', 'organization')
    serializer_class = CapacitySerializer
    permission_classes = [IsProjectManager]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ['resource', 'organization']
    ordering = ['resource', '-start_date']

    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return self.queryset

        org_ids = user.organizations.filter(is_active=True).values_list('id', flat=True)
        return self.queryset.filter(organization_id__in=org_ids)


class AllocationViewSet(viewsets.ModelViewSet):
    """ViewSet for Allocation management."""
    queryset = Allocation.objects.select_related('resource', 'project', 'requested_by', 'approved_by')
    serializer_class = AllocationSerializer
    permission_classes = [IsProjectManager]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ['project', 'resource', 'status']
    ordering_fields = ['start_date', 'end_date', 'created']
    ordering = ['project', 'resource', '-start_date']

    def get_serializer_class(self):
        if self.action == 'create':
            return AllocationCreateSerializer
        return AllocationSerializer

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
        serializer.save(project=project, requested_by=self.request.user)

    def get_project(self):
        project_id = self.request.data.get('project') or self.request.query_params.get('project')
        if not project_id and hasattr(self.request, 'project'):
            project_id = self.request.project.id
        if project_id:
            from projects.models import Project
            return Project.objects.get(id=project_id)
        return None

    @action(detail=True, methods=['post'])
    def approve(self, request, pk=None):
        """Approve allocation request."""
        allocation = self.get_object()
        if allocation.status != Allocation.Status.REQUESTED:
            return Response({'detail': 'Only requested allocations can be approved'}, status=status.HTTP_400_BAD_REQUEST)

        allocation.status = Allocation.Status.APPROVED
        allocation.approved_by = request.user
        allocation.approved_at = timezone.now()
        allocation.save(update_fields=['status', 'approved_by', 'approved_at', 'modified'])

        return Response(AllocationSerializer(allocation, context={'request': request}).data)

    @action(detail=True, methods=['post'])
    def reject(self, request, pk=None):
        """Reject allocation request."""
        allocation = self.get_object()
        if allocation.status != Allocation.Status.REQUESTED:
            return Response({'detail': 'Only requested allocations can be rejected'}, status=status.HTTP_400_BAD_REQUEST)

        allocation.status = Allocation.Status.REJECTED
        allocation.save(update_fields=['status', 'modified'])

        return Response({'detail': 'Allocation rejected'})

    @action(detail=True, methods=['post'])
    def activate(self, request, pk=None):
        """Activate approved allocation."""
        allocation = self.get_object()
        if allocation.status != Allocation.Status.APPROVED:
            return Response({'detail': 'Only approved allocations can be activated'}, status=status.HTTP_400_BAD_REQUEST)

        allocation.status = Allocation.Status.ACTIVE
        allocation.save(update_fields=['status', 'modified'])

        return Response(AllocationSerializer(allocation, context={'request': request}).data)


class TimesheetViewSet(viewsets.ModelViewSet):
    """ViewSet for Timesheet management."""
    queryset = Timesheet.objects.select_related('resource', 'project', 'submitted_by', 'approved_by', 'rejected_by').prefetch_related('entries__task')
    serializer_class = TimesheetSerializer
    permission_classes = [IsProjectMember]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ['project', 'resource', 'status']
    ordering = ['resource', '-period_start']

    def get_serializer_class(self):
        if self.action == 'create':
            return TimesheetCreateSerializer
        return TimesheetSerializer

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

    @action(detail=True, methods=['post'])
    def submit(self, request, pk=None):
        """Submit timesheet for approval."""
        timesheet = self.get_object()
        if timesheet.status != Timesheet.Status.DRAFT:
            return Response({'detail': 'Only draft timesheets can be submitted'}, status=status.HTTP_400_BAD_REQUEST)

        serializer = TimesheetSubmitSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        timesheet.status = Timesheet.Status.SUBMITTED
        timesheet.submitted_at = timezone.now()
        timesheet.submitted_by = request.user
        timesheet.save(update_fields=['status', 'submitted_at', 'submitted_by', 'modified'])

        return Response(TimesheetSerializer(timesheet, context={'request': request}).data)

    @action(detail=True, methods=['post'])
    def approve(self, request, pk=None):
        """Approve timesheet."""
        timesheet = self.get_object()
        if timesheet.status != Timesheet.Status.SUBMITTED:
            return Response({'detail': 'Only submitted timesheets can be approved'}, status=status.HTTP_400_BAD_REQUEST)

        serializer = TimesheetApprovalSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        if serializer.validated_data['action'] == 'approve':
            timesheet.status = Timesheet.Status.APPROVED
            timesheet.approved_at = timezone.now()
            timesheet.approved_by = request.user
        else:
            timesheet.status = Timesheet.Status.REJECTED
            timesheet.rejected_at = timezone.now()
            timesheet.rejected_by = request.user
            timesheet.rejection_reason = serializer.validated_data.get('rejection_reason', '')

        timesheet.save(update_fields=['status', 'approved_at', 'approved_by', 'rejected_at', 'rejected_by', 'rejection_reason', 'modified'])

        return Response(TimesheetSerializer(timesheet, context={'request': request}).data)

    @action(detail=False, methods=['get'])
    def my_timesheets(self, request):
        """Get current user's timesheets."""
        try:
            resource = request.user.resource
        except Resource.DoesNotExist:
            return Response({'detail': 'No resource profile found'}, status=status.HTTP_404_NOT_FOUND)

        timesheets = self.get_queryset().filter(resource=resource)
        serializer = self.get_serializer(timesheets, many=True)
        return Response(serializer.data)


class TimesheetEntryViewSet(viewsets.ModelViewSet):
    """ViewSet for Timesheet Entry management."""
    queryset = TimesheetEntry.objects.select_related('timesheet', 'task', 'allocation')
    serializer_class = TimesheetEntrySerializer
    permission_classes = [IsProjectMember]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ['timesheet', 'task', 'date']
    ordering = ['timesheet', 'date']

    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return self.queryset

        project_ids = user.projects.filter(is_active=True).values_list('id', flat=True)
        return self.queryset.filter(timesheet__project_id__in=project_ids)


class HolidayViewSet(viewsets.ModelViewSet):
    """ViewSet for Holiday management."""
    queryset = Holiday.objects.select_related('organization').prefetch_related('resources', 'teams')
    serializer_class = HolidaySerializer
    permission_classes = [IsProjectManager]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ['organization', 'holiday_type', 'is_global']
    ordering = ['-start_date']

    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return self.queryset

        org_ids = user.organizations.filter(is_active=True).values_list('id', flat=True)
        return self.queryset.filter(organization_id__in=org_ids)


class WorkLogViewSet(viewsets.ModelViewSet):
    """ViewSet for Work Log (timer) management."""
    queryset = WorkLog.objects.select_related('task', 'user', 'project')
    serializer_class = WorkLogSerializer
    permission_classes = [IsProjectMember]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ['task', 'user', 'project', 'date', 'is_billable']
    ordering = ['-started_at']

    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return self.queryset

        project_ids = user.projects.filter(is_active=True).values_list('id', flat=True)
        return self.queryset.filter(
            Q(user=user) | Q(project_id__in=project_ids)
        ).distinct()

    def get_serializer_class(self):
        if self.action in ['start_timer', 'stop_timer']:
            return WorkLogTimerSerializer
        return WorkLogSerializer

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context['project'] = getattr(self.request, 'project', None)
        return context

    def perform_create(self, serializer):
        project = self.get_project()
        serializer.save(project=project, user=self.request.user)

    def get_project(self):
        project_id = self.request.data.get('project') or self.request.query_params.get('project')
        if not project_id and hasattr(self.request, 'project'):
            project_id = self.request.project.id
        if project_id:
            from projects.models import Project
            return Project.objects.get(id=project_id)
        return None

    @action(detail=False, methods=['post'])
    def start_timer(self, request):
        """Start a timer for a task."""
        serializer = WorkLogTimerSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        task_id = serializer.validated_data['task_id']
        description = serializer.validated_data.get('description', '')

        from projects.models import Task
        try:
            task = Task.objects.get(id=task_id, is_active=True)
        except Task.DoesNotExist:
            return Response({'detail': 'Task not found'}, status=status.HTTP_404_NOT_FOUND)

        # Check if user already has a running timer
        running = WorkLog.objects.filter(user=request.user, is_running=True).first()
        if running:
            return Response({'detail': 'Timer already running', 'running_timer': WorkLogSerializer(running, context={'request': request}).data}, status=status.HTTP_400_BAD_REQUEST)

        worklog = WorkLog.objects.create(
            task=task,
            user=request.user,
            project=task.project,
            date=timezone.now().date(),
            started_at=timezone.now(),
            description=description,
            is_running=True,
        )

        return Response(WorkLogSerializer(worklog, context={'request': request}).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['post'])
    def stop_timer(self, request, pk=None):
        """Stop a running timer."""
        worklog = self.get_object()

        if not worklog.is_running:
            return Response({'detail': 'Timer not running'}, status=status.HTTP_400_BAD_REQUEST)

        if worklog.user != request.user and not request.user.is_superuser:
            return Response({'detail': 'Permission denied'}, status=status.HTTP_403_FORBIDDEN)

        worklog.stop_timer()

        return Response(WorkLogSerializer(worklog, context={'request': request}).data)

    @action(detail=False, methods=['get'])
    def running(self, request):
        """Get user's running timer."""
        running = WorkLog.objects.filter(user=request.user, is_running=True).first()
        if running:
            return Response(WorkLogSerializer(running, context={'request': request}).data)
        return Response({'running': False})


class ResourceRequestViewSet(viewsets.ModelViewSet):
    """ViewSet for Resource Request management."""
    queryset = ResourceRequest.objects.select_related('project', 'requested_by', 'approved_by', 'fulfilled_by')
    serializer_class = ResourceRequestSerializer
    permission_classes = [IsProjectManager]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ['project', 'status', 'resource_type']
    ordering = ['project', '-created']

    def get_serializer_class(self):
        if self.action == 'create':
            return ResourceRequestCreateSerializer
        return ResourceRequestSerializer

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
        serializer.save(project=project, requested_by=self.request.user)

    def get_project(self):
        project_id = self.request.data.get('project') or self.request.query_params.get('project')
        if not project_id and hasattr(self.request, 'project'):
            project_id = self.request.project.id
        if project_id:
            from projects.models import Project
            return Project.objects.get(id=project_id)
        return None

    @action(detail=True, methods=['post'])
    def approve(self, request, pk=None):
        """Approve resource request."""
        req = self.get_object()
        if req.status != ResourceRequest.Status.SUBMITTED:
            return Response({'detail': 'Only submitted requests can be approved'}, status=status.HTTP_400_BAD_REQUEST)

        req.status = ResourceRequest.Status.APPROVED
        req.approved_by = request.user
        req.approved_at = timezone.now()
        req.save(update_fields=['status', 'approved_by', 'approved_at', 'modified'])

        return Response(ResourceRequestSerializer(req, context={'request': request}).data)

    @action(detail=True, methods=['post'])
    def fulfill(self, request, pk=None):
        """Fulfill resource request with a specific resource."""
        req = self.get_object()
        if req.status != ResourceRequest.Status.APPROVED:
            return Response({'detail': 'Only approved requests can be fulfilled'}, status=status.HTTP_400_BAD_REQUEST)

        resource_id = request.data.get('resource_id')
        try:
            resource = Resource.objects.get(id=resource_id, is_active=True)
        except Resource.DoesNotExist:
            return Response({'detail': 'Resource not found'}, status=status.HTTP_404_NOT_FOUND)

        req.status = ResourceRequest.Status.FULFILLED
        req.fulfilled_by = resource
        req.save(update_fields=['status', 'fulfilled_by', 'modified'])

        # Create allocation
        Allocation.objects.create(
            project=req.project,
            resource=resource,
            allocation_percentage=100,
            hours_per_week=req.hours_per_week,
            start_date=req.start_date,
            end_date=req.end_date,
            role=req.role,
            status=Allocation.Status.ACTIVE,
            requested_by=request.user,
            approved_by=request.user,
            approved_at=timezone.now(),
        )

        return Response(ResourceRequestSerializer(req, context={'request': request}).data)


# Utilization reports
class UtilizationViewSet(viewsets.ViewSet):
    """ViewSet for utilization reports."""
    permission_classes = [IsProjectManager]

    def list(self, request):
        """Get utilization report for project/team."""
        project_id = request.query_params.get('project_id')
        team_id = request.query_params.get('team_id')
        period_start = request.query_params.get('period_start')
        period_end = request.query_params.get('period_end')

        if not period_start or not period_end:
            return Response({'detail': 'period_start and period_end required'}, status=status.HTTP_400_BAD_REQUEST)

        period_start = timezone.datetime.strptime(period_start, '%Y-%m-%d').date()
        period_end = timezone.datetime.strptime(period_end, '%Y-%m-%d').date()

        if project_id:
            from projects.models import Project
            try:
                project = Project.objects.get(id=project_id)
            except Project.DoesNotExist:
                return Response({'detail': 'Project not found'}, status=status.HTTP_404_NOT_FOUND)

            # Get project members with resources
            members = project.project_memberships.filter(is_active=True).select_related('user__resource')
            resources = [m.user.resource for m in members if hasattr(m.user, 'resource')]

        elif team_id:
            from accounts.models import Team
            try:
                team = Team.objects.get(id=team_id)
            except Team.DoesNotExist:
                return Response({'detail': 'Team not found'}, status=status.HTTP_404_NOT_FOUND)

            members = team.team_memberships.filter(is_active=True).select_related('user__resource')
            resources = [m.user.resource for m in members if hasattr(m.user, 'resource')]
            team_data = {'id': str(team.id), 'name': team.name}

        else:
            return Response({'detail': 'project_id or team_id required'}, status=status.HTTP_400_BAD_REQUEST)

        member_data = []
        total_capacity = 0
        total_allocated = 0

        for resource in resources:
            # Calculate capacity
            capacity = Capacity.objects.filter(
                resource=resource,
                start_date__lte=period_end,
                end_date__gte=period_start
            ).first()

            cap_hours = 0
            if capacity:
                current = max(capacity.start_date, period_start)
                end = min(capacity.end_date, period_end)
                while current <= end:
                    cap_hours += float(capacity.get_capacity_for_date(current))
                    current += timezone.timedelta(days=1)

            # Calculate allocated hours
            allocations = resource.allocations.filter(
                status=Allocation.Status.ACTIVE,
                start_date__lte=period_end,
                end_date__gte=period_start
            )
            alloc_hours = sum(
                float(a.get_allocated_hours(max(a.start_date, period_start), min(a.end_date, period_end)))
                for a in allocations
            )

            # Calculate logged hours
            logged_hours = TimesheetEntry.objects.filter(
                timesheet__resource=resource,
                date__gte=period_start,
                date__lte=period_end
            ).aggregate(total=Sum('hours'))['total'] or 0

            utilization = (float(logged_hours) / cap_hours * 100) if cap_hours > 0 else 0

            member_data.append({
                'resource': ResourceSimpleSerializer(resource, context={'request': request}).data,
                'period_start': period_start,
                'period_end': period_end,
                'total_capacity_hours': round(cap_hours, 1),
                'allocated_hours': round(alloc_hours, 1),
                'logged_hours': float(logged_hours),
                'utilization_percentage': round(utilization, 1),
                'overallocation': alloc_hours > cap_hours,
                'allocations': AllocationSimpleSerializer(allocations, many=True, context={'request': request}).data,
            })

            total_capacity += cap_hours
            total_allocated += alloc_hours

        team_utilization = (total_allocated / total_capacity * 100) if total_capacity > 0 else 0

        response_data = {
            'period_start': period_start,
            'period_end': period_end,
            'members': member_data,
            'team_capacity': round(total_capacity, 1),
            'team_allocated': round(total_allocated, 1),
            'team_utilization': round(team_utilization, 1),
        }

        if team_id:
            response_data['team'] = team_data

        serializer = TeamUtilizationSerializer(response_data)
        return Response(serializer.data)