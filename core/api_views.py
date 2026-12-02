"""
API Views for Project Monitor REST API.
"""
from rest_framework import viewsets, permissions, filters, status
from rest_framework.decorators import action
from rest_framework.response import Response
from django_filters.rest_framework import DjangoFilterBackend
from django.db.models import Q, Count, Sum, Avg
from django.utils import timezone

from projects.models import Project, ProjectMember, Milestone, ProjectFile, ProjectActivity
from tasks.models import Task, TaskComment, TaskAttachment, TimeEntry, Tag, KanbanBoard, KanbanColumn, TaskDependency
from teams.models import User, Team, Membership, Notification, NotificationPreference
from analytics.models import Report, Metric, Dashboard, Widget, AnalyticsEvent, ProjectSnapshot
from dashboard.models import ThreeDScene, ThreeDObject, ThreeDDataSource, ThreeDViewState, ThreeDExport
from core.serializers import (
    ProjectSerializer, ProjectListSerializer, ProjectMemberSerializer,
    MilestoneSerializer, ProjectFileSerializer, ProjectActivitySerializer,
    TaskSerializer, TaskListSerializer, TaskCommentSerializer,
    TaskAttachmentSerializer, TimeEntrySerializer, TagSerializer,
    KanbanBoardSerializer, KanbanColumnSerializer, TaskDependencySerializer,
    UserSerializer, UserDetailSerializer, TeamSerializer, MembershipSerializer,
    NotificationSerializer, NotificationPreferenceSerializer,
    ReportSerializer, MetricSerializer, DashboardSerializer, WidgetSerializer,
    AnalyticsEventSerializer, ProjectSnapshotSerializer,
    ThreeDSceneSerializer, ThreeDObjectSerializer, ThreeDDataSourceSerializer,
    ThreeDViewStateSerializer, ThreeDExportSerializer,
)


class IsOwnerOrReadOnly(permissions.BasePermission):
    """Custom permission to only allow owners to edit."""
    
    def has_object_permission(self, request, view, obj):
        if request.method in permissions.SAFE_METHODS:
            return True
        return obj.owner == request.user


class IsProjectMember(permissions.BasePermission):
    """Permission for project members."""
    
    def has_object_permission(self, request, view, obj):
        project = getattr(obj, 'project', None)
        if not project:
            project = obj
        return project.members.filter(user=request.user, is_active=True).exists()


class IsTeamMember(permissions.BasePermission):
    """Permission for team members."""
    
    def has_object_permission(self, request, view, obj):
        team = getattr(obj, 'team', None)
        if not team:
            return False
        return team.memberships.filter(user=request.user, is_active=True).exists()


# Project ViewSets
class ProjectViewSet(viewsets.ModelViewSet):
    """ViewSet for Project model."""
    queryset = Project.objects.all()
    serializer_class = ProjectSerializer
    permission_classes = [permissions.IsAuthenticated, IsProjectMember]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['status', 'visibility', 'is_active', 'team', 'owner']
    search_fields = ['name', 'key', 'description']
    ordering_fields = ['created_at', 'updated_at', 'name', 'start_date', 'end_date']
    ordering = ['-updated_at']
    
    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return Project.objects.all()
        return Project.objects.filter(
            Q(owner=user) | Q(members__user=user, members__is_active=True)
        ).distinct().select_related('owner', 'team').prefetch_related('members__user')
    
    def get_serializer_class(self):
        if self.action == 'list':
            return ProjectListSerializer
        return ProjectSerializer
    
    def perform_create(self, serializer):
        serializer.save(owner=self.request.user)
    
    @action(detail=True, methods=['get'])
    def members(self, request, pk=None):
        project = self.get_object()
        members = project.members.filter(is_active=True)
        serializer = ProjectMemberSerializer(members, many=True)
        return Response(serializer.data)
    
    @action(detail=True, methods=['post'])
    def add_member(self, request, pk=None):
        project = self.get_object()
        serializer = ProjectMemberSerializer(data=request.data, context={'project': project})
        if serializer.is_valid():
            serializer.save(project=project, added_by=request.user)
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
    
    @action(detail=True, methods=['get'])
    def milestones(self, request, pk=None):
        project = self.get_object()
        milestones = project.milestones.all()
        serializer = MilestoneSerializer(milestones, many=True)
        return Response(serializer.data)
    
    @action(detail=True, methods=['get'])
    def activities(self, request, pk=None):
        project = self.get_object()
        activities = project.activities.select_related('user').order_by('-created_at')[:50]
        serializer = ProjectActivitySerializer(activities, many=True)
        return Response(serializer.data)
    
    @action(detail=True, methods=['get'])
    def stats(self, request, pk=None):
        project = self.get_object()
        tasks = project.tasks.all()
        
        return Response({
            'total_tasks': tasks.count(),
            'completed_tasks': tasks.filter(status='done').count(),
            'in_progress_tasks': tasks.filter(status='in_progress').count(),
            'overdue_tasks': tasks.filter(
                status__in=['backlog', 'todo', 'in_progress', 'in_review'],
                due_date__lt=timezone.now().date()
            ).count(),
            'progress_percentage': project.progress_percentage,
            'members_count': project.members.filter(is_active=True).count(),
        })


class ProjectMemberViewSet(viewsets.ModelViewSet):
    """ViewSet for ProjectMember model."""
    queryset = ProjectMember.objects.all()
    serializer_class = ProjectMemberSerializer
    permission_classes = [permissions.IsAuthenticated, IsProjectMember]
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ['project', 'user', 'role', 'is_active']
    
    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return ProjectMember.objects.all()
        return ProjectMember.objects.filter(
            Q(project__owner=user) | Q(project__members__user=user, project__members__is_active=True)
        ).distinct()


class MilestoneViewSet(viewsets.ModelViewSet):
    """ViewSet for Milestone model."""
    queryset = Milestone.objects.all()
    serializer_class = MilestoneSerializer
    permission_classes = [permissions.IsAuthenticated, IsProjectMember]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ['project', 'is_completed']
    ordering_fields = ['due_date', 'created_at']
    ordering = ['due_date']
    
    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return Milestone.objects.all()
        return Milestone.objects.filter(
            Q(project__owner=user) | Q(project__members__user=user, project__members__is_active=True)
        ).distinct()


class ProjectFileViewSet(viewsets.ModelViewSet):
    """ViewSet for ProjectFile model."""
    queryset = ProjectFile.objects.all()
    serializer_class = ProjectFileSerializer
    permission_classes = [permissions.IsAuthenticated, IsProjectMember]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ['project']
    ordering_fields = ['created_at']
    ordering = ['-created_at']
    
    def perform_create(self, serializer):
        serializer.save(uploaded_by=self.request.user)


class ProjectActivityViewSet(viewsets.ReadOnlyModelViewSet):
    """ViewSet for ProjectActivity model."""
    queryset = ProjectActivity.objects.all()
    serializer_class = ProjectActivitySerializer
    permission_classes = [permissions.IsAuthenticated, IsProjectMember]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ['project', 'user', 'activity_type']
    ordering_fields = ['created_at']
    ordering = ['-created_at']


# Task ViewSets
class TaskViewSet(viewsets.ModelViewSet):
    """ViewSet for Task model."""
    queryset = Task.objects.all()
    serializer_class = TaskSerializer
    permission_classes = [permissions.IsAuthenticated, IsProjectMember]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['project', 'status', 'priority', 'task_type', 'assignee', 'milestone', 'column', 'is_blocked']
    search_fields = ['title', 'description']
    ordering_fields = ['created_at', 'updated_at', 'due_date', 'priority', 'position']
    ordering = ['project', 'position', '-priority', 'due_date']
    
    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return Task.objects.all()
        return Task.objects.for_user(user).with_relations()
    
    def get_serializer_class(self):
        if self.action == 'list':
            return TaskListSerializer
        return TaskSerializer
    
    @action(detail=True, methods=['post'])
    def add_comment(self, request, pk=None):
        task = self.get_object()
        serializer = TaskCommentSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save(task=task, author=request.user)
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
    
    @action(detail=True, methods=['get'])
    def comments(self, request, pk=None):
        task = self.get_object()
        comments = task.comments.select_related('author').prefetch_related('mentions').order_by('created_at')
        serializer = TaskCommentSerializer(comments, many=True)
        return Response(serializer.data)
    
    @action(detail=True, methods=['post'])
    def add_attachment(self, request, pk=None):
        task = self.get_object()
        serializer = TaskAttachmentSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save(task=task, uploaded_by=request.user)
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
    
    @action(detail=True, methods=['post'])
    def log_time(self, request, pk=None):
        task = self.get_object()
        serializer = TimeEntrySerializer(data=request.data)
        if serializer.is_valid():
            serializer.save(task=task, user=request.user)
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
    
    @action(detail=True, methods=['get'])
    def time_entries(self, request, pk=None):
        task = self.get_object()
        entries = task.time_entries.select_related('user').order_by('-date')
        serializer = TimeEntrySerializer(entries, many=True)
        return Response(serializer.data)
    
    @action(detail=True, methods=['get'])
    def subtasks(self, request, pk=None):
        task = self.get_object()
        subtasks = task.subtasks.select_related('assignee', 'column')
        serializer = TaskListSerializer(subtasks, many=True)
        return Response(serializer.data)
    
    @action(detail=True, methods=['post'])
    def move(self, request, pk=None):
        """Move task to new column/status."""
        task = self.get_object()
        column_id = request.data.get('column_id')
        position = request.data.get('position', 0)
        
        if column_id:
            try:
                column = KanbanColumn.objects.get(id=column_id, board__project=task.project)
                task.column = column
                task.status = column.status
            except KanbanColumn.DoesNotExist:
                return Response({'error': 'Invalid column'}, status=status.HTTP_400_BAD_REQUEST)
        
        task.position = position
        task.save(update_fields=['column', 'status', 'position', 'updated_at'])
        
        serializer = self.get_serializer(task)
        return Response(serializer.data)
    
    @action(detail=True, methods=['post'])
    def add_tag(self, request, pk=None):
        task = self.get_object()
        tag_id = request.data.get('tag_id')
        if tag_id:
            try:
                tag = Tag.objects.get(id=tag_id, project=task.project)
                task.tags.add(tag)
            except Tag.DoesNotExist:
                return Response({'error': 'Invalid tag'}, status=status.HTTP_400_BAD_REQUEST)
        return Response({'status': 'tag added'})
    
    @action(detail=True, methods=['post'])
    def remove_tag(self, request, pk=None):
        task = self.get_object()
        tag_id = request.data.get('tag_id')
        if tag_id:
            task.tags.remove(tag_id)
        return Response({'status': 'tag removed'})


class TaskCommentViewSet(viewsets.ModelViewSet):
    """ViewSet for TaskComment model."""
    queryset = TaskComment.objects.all()
    serializer_class = TaskCommentSerializer
    permission_classes = [permissions.IsAuthenticated, IsProjectMember]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ['task', 'author', 'is_system']
    ordering_fields = ['created_at']
    ordering = ['created_at']
    
    def perform_create(self, serializer):
        serializer.save(author=self.request.user)


class TaskAttachmentViewSet(viewsets.ModelViewSet):
    """ViewSet for TaskAttachment model."""
    queryset = TaskAttachment.objects.all()
    serializer_class = TaskAttachmentSerializer
    permission_classes = [permissions.IsAuthenticated, IsProjectMember]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ['task']
    ordering_fields = ['created_at']
    ordering = ['-created_at']
    
    def perform_create(self, serializer):
        serializer.save(uploaded_by=self.request.user)


class TimeEntryViewSet(viewsets.ModelViewSet):
    """ViewSet for TimeEntry model."""
    queryset = TimeEntry.objects.all()
    serializer_class = TimeEntrySerializer
    permission_classes = [permissions.IsAuthenticated, IsProjectMember]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ['task', 'user', 'date', 'is_billable']
    ordering_fields = ['date', 'created_at']
    ordering = ['-date', '-created_at']
    
    def perform_create(self, serializer):
        serializer.save(user=self.request.user)


class TagViewSet(viewsets.ModelViewSet):
    """ViewSet for Tag model."""
    queryset = Tag.objects.all()
    serializer_class = TagSerializer
    permission_classes = [permissions.IsAuthenticated, IsProjectMember]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['project']
    search_fields = ['name']
    ordering_fields = ['name', 'created_at']
    ordering = ['name']
    
    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return Tag.objects.all()
        return Tag.objects.filter(
            project__members__user=user,
            project__members__is_active=True
        ).distinct()


class KanbanBoardViewSet(viewsets.ModelViewSet):
    """ViewSet for KanbanBoard model."""
    queryset = KanbanBoard.objects.all()
    serializer_class = KanbanBoardSerializer
    permission_classes = [permissions.IsAuthenticated, IsProjectMember]
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ['project', 'is_default']
    
    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return KanbanBoard.objects.all()
        return KanbanBoard.objects.filter(
            Q(project__owner=user) | Q(project__members__user=user, project__members__is_active=True)
        ).distinct()


class KanbanColumnViewSet(viewsets.ModelViewSet):
    """ViewSet for KanbanColumn model."""
    queryset = KanbanColumn.objects.all()
    serializer_class = KanbanColumnSerializer
    permission_classes = [permissions.IsAuthenticated, IsProjectMember]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ['board', 'status']
    ordering_fields = ['order']
    ordering = ['board', 'order']


class TaskDependencyViewSet(viewsets.ModelViewSet):
    """ViewSet for TaskDependency model."""
    queryset = TaskDependency.objects.all()
    serializer_class = TaskDependencySerializer
    permission_classes = [permissions.IsAuthenticated, IsProjectMember]
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ['from_task', 'to_task', 'dependency_type']


# Team ViewSets
class TeamViewSet(viewsets.ModelViewSet):
    """ViewSet for Team model."""
    queryset = Team.objects.all()
    serializer_class = TeamSerializer
    permission_classes = [permissions.IsAuthenticated, IsTeamMember]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['is_public', 'owner']
    search_fields = ['name', 'description', 'slug']
    ordering_fields = ['created_at', 'updated_at', 'name']
    ordering = ['-updated_at']
    
    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return Team.objects.all()
        return Team.objects.filter(
            memberships__user=user,
            memberships__is_active=True
        ).distinct()
    
    def get_serializer_class(self):
        if self.action == 'create':
            return TeamCreateSerializer
        return TeamSerializer
    
    def perform_create(self, serializer):
        serializer.save(owner=self.request.user)
    
    @action(detail=True, methods=['get'])
    def members(self, request, pk=None):
        team = self.get_object()
        members = team.memberships.filter(is_active=True)
        serializer = MembershipSerializer(members, many=True)
        return Response(serializer.data)
    
    @action(detail=True, methods=['post'])
    def add_member(self, request, pk=None):
        team = self.get_object()
        serializer = MembershipSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save(team=team, added_by=request.user)
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
    
    @action(detail=True, methods=['get'])
    def projects(self, request, pk=None):
        team = self.get_object()
        projects = team.projects.filter(is_active=True)
        serializer = ProjectListSerializer(projects, many=True)
        return Response(serializer.data)


class MembershipViewSet(viewsets.ModelViewSet):
    """ViewSet for Membership model."""
    queryset = Membership.objects.all()
    serializer_class = MembershipSerializer
    permission_classes = [permissions.IsAuthenticated, IsTeamMember]
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ['team', 'user', 'role', 'is_active']
    
    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return Membership.objects.all()
        return Membership.objects.filter(
            Q(team__memberships__user=user, team__memberships__is_active=True) |
            Q(user=user)
        ).distinct()


class UserViewSet(viewsets.ReadOnlyModelViewSet):
    """ViewSet for User model (read-only)."""
    queryset = User.objects.all()
    serializer_class = UserSerializer
    permission_classes = [permissions.IsAuthenticated]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    search_fields = ['username', 'email', 'first_name', 'last_name']
    ordering_fields = ['username', 'date_joined', 'last_seen']
    ordering = ['username']
    
    def get_serializer_class(self):
        if self.action == 'retrieve':
            return UserDetailSerializer
        return UserSerializer
    
    @action(detail=False, methods=['get'])
    def me(self, request):
        serializer = UserDetailSerializer(request.user, context={'request': request})
        return Response(serializer.data)
    
    @action(detail=False, methods=['patch'])
    def update_me(self, request):
        serializer = UserSerializer(request.user, data=request.data, partial=True, context={'request': request})
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


# Notification ViewSets
class NotificationViewSet(viewsets.ModelViewSet):
    """ViewSet for Notification model."""
    queryset = Notification.objects.all()
    serializer_class = NotificationSerializer
    permission_classes = [permissions.IsAuthenticated]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ['notification_type', 'is_read']
    ordering_fields = ['created_at']
    ordering = ['-created_at']
    
    def get_queryset(self):
        return Notification.objects.filter(recipient=self.request.user)
    
    @action(detail=True, methods=['post'])
    def mark_read(self, request, pk=None):
        notification = self.get_object()
        notification.mark_as_read()
        return Response({'status': 'marked as read'})
    
    @action(detail=False, methods=['post'])
    def mark_all_read(self, request):
        Notification.objects.filter(recipient=request.user, is_read=False).update(
            is_read=True, read_at=timezone.now()
        )
        return Response({'status': 'all marked as read'})
    
    @action(detail=False, methods=['get'])
    def unread_count(self, request):
        count = Notification.objects.filter(recipient=request.user, is_read=False).count()
        return Response({'count': count})


class NotificationPreferenceViewSet(viewsets.ModelViewSet):
    """ViewSet for NotificationPreference model."""
    queryset = NotificationPreference.objects.all()
    serializer_class = NotificationPreferenceSerializer
    permission_classes = [permissions.IsAuthenticated]
    
    def get_queryset(self):
        return NotificationPreference.objects.filter(user=self.request.user)
    
    def get_object(self):
        obj, created = NotificationPreference.objects.get_or_create(user=self.request.user)
        return obj


# Analytics ViewSets
class MetricViewSet(viewsets.ModelViewSet):
    """ViewSet for Metric model."""
    queryset = Metric.objects.filter(is_active=True)
    serializer_class = MetricSerializer
    permission_classes = [permissions.IsAuthenticated]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    search_fields = ['name', 'description']
    ordering_fields = ['name', 'created_at']
    ordering = ['name']


class WidgetViewSet(viewsets.ModelViewSet):
    """ViewSet for Widget model."""
    queryset = Widget.objects.all()
    serializer_class = WidgetSerializer
    permission_classes = [permissions.IsAuthenticated]
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ['dashboard', 'widget_type', 'is_active']
    ordering_fields = ['order', 'created_at']
    ordering = ['dashboard', 'order']


class DashboardViewSet(viewsets.ModelViewSet):
    """ViewSet for Dashboard model."""
    queryset = Dashboard.objects.all()
    serializer_class = DashboardSerializer
    permission_classes = [permissions.IsAuthenticated]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['project', 'team', 'is_default', 'is_public']
    search_fields = ['name', 'description']
    ordering_fields = ['created_at', 'updated_at']
    ordering = ['-is_default', '-updated_at']
    
    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return Dashboard.objects.all()
        return Dashboard.objects.filter(
            Q(owner=user) | Q(shared_with=user) | Q(is_public=True)
        ).distinct()
    
    def perform_create(self, serializer):
        serializer.save(owner=self.request.user)
    
    @action(detail=True, methods=['get'])
    def data(self, request, pk=None):
        dashboard = self.get_object()
        widgets = dashboard.widgets.filter(is_active=True)
        data = {}
        for widget in widgets:
            # Would call actual data fetching logic
            data[widget.id] = {'widget': widget.name, 'type': widget.widget_type}
        return Response(data)


class ReportViewSet(viewsets.ModelViewSet):
    """ViewSet for Report model."""
    queryset = Report.objects.all()
    serializer_class = ReportSerializer
    permission_classes = [permissions.IsAuthenticated]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['report_type', 'project', 'team', 'is_public', 'is_scheduled']
    search_fields = ['name', 'description']
    ordering_fields = ['created_at', 'updated_at']
    ordering = ['-updated_at']
    
    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return Report.objects.all()
        return Report.objects.filter(
            Q(owner=user) | Q(shared_with=user) | Q(is_public=True)
        ).distinct()
    
    def perform_create(self, serializer):
        serializer.save(owner=self.request.user)
    
    @action(detail=True, methods=['get'])
    def data(self, request, pk=None):
        report = self.get_object()
        from analytics.views import generate_report_data
        data = generate_report_data(report)
        return Response(data)


class AnalyticsEventViewSet(viewsets.ReadOnlyModelViewSet):
    """ViewSet for AnalyticsEvent model."""
    queryset = AnalyticsEvent.objects.all()
    serializer_class = AnalyticsEventSerializer
    permission_classes = [permissions.IsAuthenticated]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ['event_type', 'user', 'project', 'task', 'dashboard']
    ordering_fields = ['created_at']
    ordering = ['-created_at']


class ProjectSnapshotViewSet(viewsets.ReadOnlyModelViewSet):
    """ViewSet for ProjectSnapshot model."""
    queryset = ProjectSnapshot.objects.all()
    serializer_class = ProjectSnapshotSerializer
    permission_classes = [permissions.IsAuthenticated, IsProjectMember]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ['project']
    ordering_fields = ['date']
    ordering = ['-date']


# 3D ViewSets
class ThreeDSceneViewSet(viewsets.ModelViewSet):
    """ViewSet for ThreeDScene model."""
    queryset = ThreeDScene.objects.all()
    serializer_class = ThreeDSceneSerializer
    permission_classes = [permissions.IsAuthenticated]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['scene_type', 'project', 'owner', 'is_public', 'is_template']
    search_fields = ['name', 'description']
    ordering_fields = ['created_at', 'updated_at']
    ordering = ['-updated_at']
    
    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return ThreeDScene.objects.all()
        return ThreeDScene.objects.filter(
            Q(owner=user) | Q(project__members__user=user, project__members__is_active=True) | Q(is_public=True)
        ).distinct()
    
    def perform_create(self, serializer):
        serializer.save(owner=self.request.user)


class ThreeDObjectViewSet(viewsets.ModelViewSet):
    """ViewSet for ThreeDObject model."""
    queryset = ThreeDObject.objects.all()
    serializer_class = ThreeDObjectSerializer
    permission_classes = [permissions.IsAuthenticated]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['object_type', 'is_template']
    search_fields = ['name']
    ordering_fields = ['name', 'created_at']
    ordering = ['name']


class ThreeDDataSourceViewSet(viewsets.ModelViewSet):
    """ViewSet for ThreeDDataSource model."""
    queryset = ThreeDDataSource.objects.filter(is_active=True)
    serializer_class = ThreeDDataSourceSerializer
    permission_classes = [permissions.IsAuthenticated]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['source_type', 'output_format']
    search_fields = ['name']
    ordering_fields = ['name', 'created_at']
    ordering = ['name']


class ThreeDViewStateViewSet(viewsets.ModelViewSet):
    """ViewSet for ThreeDViewState model."""
    queryset = ThreeDViewState.objects.all()
    serializer_class = ThreeDViewStateSerializer
    permission_classes = [permissions.IsAuthenticated]
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ['scene', 'is_default']
    ordering_fields = ['created_at', 'updated_at']
    ordering = ['-is_default', '-updated_at']
    
    def get_queryset(self):
        return ThreeDViewState.objects.filter(user=self.request.user)
    
    def perform_create(self, serializer):
        serializer.save(user=self.request.user)


class ThreeDExportViewSet(viewsets.ModelViewSet):
    """ViewSet for ThreeDExport model."""
    queryset = ThreeDExport.objects.all()
    serializer_class = ThreeDExportSerializer
    permission_classes = [permissions.IsAuthenticated]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ['scene', 'export_type', 'status']
    ordering_fields = ['created_at']
    ordering = ['-created_at']
    
    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return ThreeDExport.objects.all()
        return ThreeDExport.objects.filter(Q(user=user) | Q(scene__owner=user)).distinct()
    
    def perform_create(self, serializer):
        serializer.save(user=self.request.user)