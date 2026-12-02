"""
Views for Agile app.
"""
from rest_framework import viewsets, status, filters
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.parsers import JSONParser, MultiPartParser, FormParser
from django_filters.rest_framework import DjangoFilterBackend
from django.db.models import Q, Count, Sum, Avg
from django.utils import timezone

from agile.models import (
    Sprint, Board, Column, Card, Swimlane, Backlog, BacklogItem,
    Epic, Roadmap, RoadmapItem, VelocityRecord, BurndownDataPoint, CumulativeFlowDataPoint
)
from agile.serializers import (
    SprintSerializer, SprintSimpleSerializer, SprintCreateSerializer,
    BoardSerializer, BoardDetailSerializer, BoardCreateSerializer,
    ColumnSerializer, ColumnSimpleSerializer, CardSerializer, CardMoveSerializer,
    SwimlaneSerializer, BacklogSerializer, BacklogItemSerializer,
    EpicSerializer, EpicSimpleSerializer,
    RoadmapSerializer, RoadmapItemSerializer, RoadmapItemSimpleSerializer,
    VelocityRecordSerializer, BurndownDataPointSerializer,
    SprintReportSerializer, VelocityChartSerializer,
)
from projects.models import Task
from core.permissions import IsProjectMember, IsProjectManager


class SprintViewSet(viewsets.ModelViewSet):
    """ViewSet for Sprint management."""
    queryset = Sprint.objects.select_related('project', 'created_by', 'updated_by', 'completed_by')
    serializer_class = SprintSerializer
    permission_classes = [IsProjectMember]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ['project', 'status']
    ordering_fields = ['start_date', 'end_date', 'created']
    ordering = ['-start_date']

    def get_serializer_class(self):
        if self.action == 'create':
            return SprintCreateSerializer
        elif self.action == 'list':
            return SprintSimpleSerializer
        return SprintSerializer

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
    def start(self, request, pk=None):
        """Start sprint."""
        sprint = self.get_object()
        if sprint.status != Sprint.Status.PLANNED:
            return Response({'detail': 'Only planned sprints can be started'}, status=status.HTTP_400_BAD_REQUEST)

        sprint.status = Sprint.Status.ACTIVE
        sprint.save(update_fields=['status', 'modified'])

        # Create velocity record
        VelocityRecord.objects.get_or_create(sprint=sprint)

        return Response(SprintSerializer(sprint, context={'request': request}).data)

    @action(detail=True, methods=['post'])
    def complete(self, request, pk=None):
        """Complete sprint."""
        sprint = self.get_object()
        if sprint.status != Sprint.Status.ACTIVE:
            return Response({'detail': 'Only active sprints can be completed'}, status=status.HTTP_400_BAD_REQUEST)

        sprint.status = Sprint.Status.COMPLETED
        sprint.completed_at = timezone.now()
        sprint.completed_by = request.user
        sprint.save(update_fields=['status', 'completed_at', 'completed_by', 'modified'])

        # Calculate velocity
        self._calculate_velocity(sprint)

        # Move incomplete tasks to backlog or next sprint
        next_sprint_id = request.data.get('next_sprint_id')
        if next_sprint_id:
            try:
                next_sprint = Sprint.objects.get(id=next_sprint_id, project=sprint.project)
                incomplete_tasks = sprint.tasks.filter(
                    is_active=True
                ).exclude(status__in=[Task.Status.DONE, Task.Status.CLOSED])
                incomplete_tasks.update(sprint=next_sprint)
            except Sprint.DoesNotExist:
                pass

        return Response(SprintSerializer(sprint, context={'request': request}).data)

    def _calculate_velocity(self, sprint):
        """Calculate and save velocity record."""
        tasks = sprint.tasks.filter(is_active=True)
        committed = tasks.aggregate(total=Sum('story_points'))['total'] or 0
        completed = tasks.filter(status__in=[Task.Status.DONE, Task.Status.CLOSED]).aggregate(total=Sum('story_points'))['total'] or 0

        # Points by type
        points_by_type = dict(
            tasks.values('task_type__category').annotate(total=Sum('story_points')).values_list('task_type__category', 'total')
        )

        # Points by assignee
        points_by_assignee = dict(
            tasks.filter(assignee__isnull=False).values('assignee__id', 'assignee__first_name', 'assignee__last_name').annotate(total=Sum('story_points')).values_list('assignee__id', 'total')
        )

        VelocityRecord.objects.update_or_create(
            sprint=sprint,
            defaults={
                'committed_points': committed,
                'completed_points': completed,
                'carried_over_points': committed - completed,
                'points_by_type': points_by_type,
                'points_by_assignee': points_by_assignee,
            }
        )

    @action(detail=True, methods=['get'])
    def report(self, request, pk=None):
        """Get sprint report."""
        sprint = self.get_object()

        # Completed and incomplete tasks
        completed_tasks = sprint.tasks.filter(status__in=[Task.Status.DONE, Task.Status.CLOSED], is_active=True)
        incomplete_tasks = sprint.tasks.exclude(status__in=[Task.Status.DONE, Task.Status.CLOSED]).filter(is_active=True)

        # Scope changes (tasks added/removed after sprint start)
        scope_changes = {
            'added_after_start': sprint.tasks.filter(created__gt=sprint.start_date, is_active=True).count(),
            'removed_after_start': 0,  # Would need historical tracking
        }

        # Team performance
        team_performance = {}
        for membership in sprint.project.project_memberships.filter(is_active=True).select_related('user'):
            user_tasks = sprint.tasks.filter(assignee=membership.user, is_active=True)
            completed = user_tasks.filter(status__in=[Task.Status.DONE, Task.Status.CLOSED])
            team_performance[str(membership.user.id)] = {
                'user': {'id': str(membership.user.id), 'name': membership.user.get_full_name()},
                'assigned_points': user_tasks.aggregate(total=Sum('story_points'))['total'] or 0,
                'completed_points': completed.aggregate(total=Sum('story_points'))['total'] or 0,
                'task_count': user_tasks.count(),
                'completed_count': completed.count(),
            }

        report_data = {
            'sprint': SprintSimpleSerializer(sprint, context={'request': request}).data,
            'velocity': VelocityRecordSerializer(sprint.velocity_record).data if hasattr(sprint, 'velocity_record') else None,
            'burndown': BurndownDataPointSerializer(sprint.burndown_data.all(), many=True).data,
            'completed_tasks': TaskSimpleSerializer(completed_tasks, many=True, context={'request': request}).data,
            'incomplete_tasks': TaskSimpleSerializer(incomplete_tasks, many=True, context={'request': request}).data,
            'scope_changes': scope_changes,
            'team_performance': team_performance,
        }

        serializer = SprintReportSerializer(report_data)
        return Response(serializer.data)

    @action(detail=True, methods=['get'])
    def burndown(self, request, pk=None):
        """Get sprint burndown data."""
        sprint = self.get_object()
        data = sprint.burndown_data.all()
        serializer = BurndownDataPointSerializer(data, many=True)
        return Response(serializer.data)

    @action(detail=False, methods=['get'])
    def velocity_chart(self, request):
        """Get velocity chart data for project."""
        project_id = request.query_params.get('project_id')
        if not project_id and hasattr(request, 'project'):
            project_id = request.project.id

        if not project_id:
            return Response({'detail': 'project_id required'}, status=status.HTTP_400_BAD_REQUEST)

        sprints = Sprint.objects.filter(
            project_id=project_id,
            status__in=[Sprint.Status.COMPLETED, Sprint.Status.CLOSED]
        ).order_by('-end_date')[:10]

        velocity_data = []
        for sprint in reversed(sprints):
            if hasattr(sprint, 'velocity_record'):
                velocity_data.append({
                    'sprint': SprintSimpleSerializer(sprint, context={'request': request}).data,
                    'completed_points': float(sprint.velocity_record.completed_points),
                    'committed_points': float(sprint.velocity_record.committed_points),
                })

        avg_velocity = sum(v['completed_points'] for v in velocity_data) / len(velocity_data) if velocity_data else 0

        return Response({
            'sprints': velocity_data,
            'average_velocity': round(avg_velocity, 1),
            'trend': [v['completed_points'] for v in velocity_data],
        })


class BoardViewSet(viewsets.ModelViewSet):
    """ViewSet for Board management."""
    queryset = Board.objects.select_related('project', 'created_by', 'updated_by').prefetch_related('columns', 'swimlanes')
    serializer_class = BoardSerializer
    permission_classes = [IsProjectMember]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ['project', 'board_type', 'is_default']
    ordering = ['project', 'name']

    def get_serializer_class(self):
        if self.action == 'create':
            return BoardCreateSerializer
        elif self.action == 'retrieve':
            return BoardDetailSerializer
        return BoardSerializer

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
    def add_column(self, request, pk=None):
        """Add column to board."""
        board = self.get_object()
        serializer = ColumnSerializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        serializer.save(board=board)
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['post'])
    def reorder_columns(self, request, pk=None):
        """Reorder board columns."""
        board = self.get_object()
        column_ids = request.data.get('column_ids', [])

        for index, col_id in enumerate(column_ids):
            Column.objects.filter(id=col_id, board=board).update(order=index)

        return Response({'detail': 'Columns reordered'})

    @action(detail=True, methods=['get'])
    def cards(self, request, pk=None):
        """Get all cards on board."""
        board = self.get_object()
        cards = board.cards.filter(is_active=True).select_related('task', 'column').order_by('column__order', 'position')
        serializer = CardSerializer(cards, many=True, context={'request': request})
        return Response(serializer.data)

    @action(detail=True, methods=['post'])
    def move_card(self, request, pk=None):
        """Move card between columns."""
        board = self.get_object()
        serializer = CardMoveSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        data = serializer.validated_data
        try:
            card = Card.objects.get(id=data['card_id'], board=board, is_active=True)
            from_column = Column.objects.get(id=data['from_column_id'], board=board)
            to_column = Column.objects.get(id=data['to_column_id'], board=board)
        except (Card.DoesNotExist, Column.DoesNotExist):
            return Response({'detail': 'Card or column not found'}, status=status.HTTP_404_NOT_FOUND)

        # Check WIP limit
        if to_column.wip_limit_enabled and to_column.wip_limit:
            current_count = to_column.cards.filter(is_active=True).count()
            if current_count >= to_column.wip_limit and card.column != to_column:
                return Response({'detail': 'WIP limit exceeded for target column'}, status=status.HTTP_400_BAD_REQUEST)

        # Update card position
        # Shift other cards in target column
        Card.objects.filter(
            board=board,
            column=to_column,
            position__gte=data['position'],
            is_active=True
        ).exclude(id=card.id).update(position=models.F('position') + 1)

        old_column = card.column
        card.column = to_column
        card.position = data['position']
        card.save(update_fields=['column', 'position', 'modified'])

        # Update task status based on column mapping
        if to_column.statuses:
            new_status = to_column.statuses[0]  # Use first mapped status
            if card.task.status != new_status:
                card.task.status = new_status
                card.task.save(update_fields=['status', 'modified'])

        # Send WebSocket event
        from core.consumers import BoardConsumer
        # Event sent via signal

        return Response(CardSerializer(card, context={'request': request}).data)

    @action(detail=True, methods=['get'])
    def cumulative_flow(self, request, pk=None):
        """Get cumulative flow diagram data."""
        board = self.get_object()
        data = board.cumulative_flow_data.all()[:90]  # Last 90 days
        serializer = CumulativeFlowDataPointSerializer(data, many=True)
        return Response(serializer.data)


class ColumnViewSet(viewsets.ModelViewSet):
    """ViewSet for Column management."""
    queryset = Column.objects.select_related('board', 'created_by', 'updated_by')
    serializer_class = ColumnSerializer
    permission_classes = [IsProjectManager]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ['board']
    ordering = ['board', 'order']

    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return self.queryset

        board_ids = Board.objects.filter(
            project__members=user,
            project__is_active=True
        ).values_list('id', flat=True)
        return self.queryset.filter(board_id__in=board_ids)


class BacklogViewSet(viewsets.ModelViewSet):
    """ViewSet for Backlog management."""
    queryset = Backlog.objects.select_related('project').prefetch_related('items__task')
    serializer_class = BacklogSerializer
    permission_classes = [IsProjectMember]
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ['project']

    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return self.queryset

        project_ids = user.projects.filter(is_active=True).values_list('id', flat=True)
        return self.queryset.filter(project_id__in=project_ids)

    @action(detail=True, methods=['post'])
    def reorder(self, request, pk=None):
        """Reorder backlog items."""
        backlog = self.get_object()
        item_ids = request.data.get('item_ids', [])

        for index, item_id in enumerate(item_ids):
            rank = (index + 1) * 1000  # Use rank values with gaps for easy insertion
            BacklogItem.objects.filter(id=item_id, backlog=backlog).update(rank=rank)

        return Response({'detail': 'Backlog reordered'})

    @action(detail=True, methods=['post'])
    def add_task(self, request, pk=None):
        """Add task to backlog."""
        backlog = self.get_object()
        task_id = request.data.get('task_id')

        try:
            task = Task.objects.get(id=task_id, project=backlog.project, is_active=True)
        except Task.DoesNotExist:
            return Response({'detail': 'Task not found'}, status=status.HTTP_404_NOT_FOUND)

        # Get max rank
        max_rank = backlog.items.aggregate(max_rank=models.Max('rank'))['max_rank'] or 0
        new_rank = max_rank + 1000

        item, created = BacklogItem.objects.get_or_create(
            backlog=backlog,
            task=task,
            defaults={'rank': new_rank, 'created_by': request.user}
        )

        if not created:
            return Response({'detail': 'Task already in backlog'}, status=status.HTTP_400_BAD_REQUEST)

        serializer = BacklogItemSerializer(item, context={'request': request})
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class EpicViewSet(viewsets.ModelViewSet):
    """ViewSet for Epic management."""
    queryset = Epic.objects.select_related('project', 'owner', 'created_by', 'updated_by')
    serializer_class = EpicSerializer
    permission_classes = [IsProjectMember]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    search_fields = ['name', 'description']
    filterset_fields = ['project', 'status', 'owner']
    ordering_fields = ['priority', 'target_start', 'target_end', 'created']
    ordering = ['project', '-priority', 'name']

    def get_serializer_class(self):
        if self.action == 'list':
            return EpicSimpleSerializer
        return EpicSerializer

    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return self.queryset

        project_ids = user.projects.filter(is_active=True).values_list('id', flat=True)
        return self.queryset.filter(project_id__in=project_ids)

    @action(detail=True, methods=['post'])
    def update_progress(self, request, pk=None):
        """Manually update epic progress."""
        epic = self.get_object()
        epic.update_progress()
        return Response(EpicSerializer(epic, context={'request': request}).data)

    @action(detail=True, methods=['get'])
    def tasks(self, request, pk=None):
        """Get epic tasks."""
        epic = self.get_object()
        tasks = epic.epic_tasks.filter(is_active=True)
        from projects.serializers import TaskSimpleSerializer
        serializer = TaskSimpleSerializer(tasks, many=True, context={'request': request})
        return Response(serializer.data)


class RoadmapViewSet(viewsets.ModelViewSet):
    """ViewSet for Roadmap management."""
    queryset = Roadmap.objects.select_related('project', 'created_by').prefetch_related('items__epic')
    serializer_class = RoadmapSerializer
    permission_classes = [IsProjectMember]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ['project', 'is_default']
    ordering = ['project', 'name']

    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return self.queryset

        project_ids = user.projects.filter(is_active=True).values_list('id', flat=True)
        return self.queryset.filter(project_id__in=project_ids)

    @action(detail=True, methods=['post'])
    def add_epic(self, request, pk=None):
        """Add epic to roadmap."""
        roadmap = self.get_object()
        serializer = RoadmapItemSerializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        serializer.save(roadmap=roadmap)
        return Response(serializer.data, status=status.HTTP_201_CREATED)


# Import models at bottom
from django.db import models