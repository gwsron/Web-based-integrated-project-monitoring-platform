"""
Views for Projects app.
"""
from rest_framework import viewsets, status, filters
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.parsers import MultiPartParser, FormParser, JSONParser
from django_filters.rest_framework import DjangoFilterBackend
from django.db.models import Q, Count, Prefetch
from django.utils import timezone

from projects.models import (
    Project, TaskType, Workflow, WorkflowStatus, Component, Version,
    Label, Task, Comment, Attachment, TaskWatch, TaskVote
)
from projects.serializers import (
    ProjectSerializer, ProjectSimpleSerializer, ProjectCreateSerializer, ProjectUpdateSerializer,
    TaskTypeSerializer, TaskTypeSimpleSerializer,
    WorkflowSerializer, WorkflowStatusSerializer,
    ComponentSerializer, VersionSerializer, LabelSerializer,
    TaskSerializer, TaskSimpleSerializer, TaskBulkUpdateSerializer,
    CommentSerializer, AttachmentSerializer, TaskWatchSerializer, TaskVoteSerializer,
)
from core.permissions import IsProjectMember, IsProjectManager, CanManageProjectMembers, CanViewProjectReports


class ProjectViewSet(viewsets.ModelViewSet):
    """ViewSet for Project management."""
    queryset = Project.objects.filter(is_active=True).select_related('owner', 'organization')
    serializer_class = ProjectSerializer
    permission_classes = [IsProjectMember]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    search_fields = ['name', 'key', 'description']
    filterset_fields = ['status', 'methodology', 'visibility', 'organization']
    ordering_fields = ['name', 'key', 'created', 'progress', 'start_date', 'end_date']
    ordering = ['-created']
    parser_classes = [JSONParser, MultiPartParser, FormParser]

    def get_serializer_class(self):
        if self.action == 'create':
            return ProjectCreateSerializer
        elif self.action in ['update', 'partial_update']:
            return ProjectUpdateSerializer
        elif self.action == 'list':
            return ProjectSimpleSerializer
        return ProjectSerializer

    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return self.queryset

        # Projects user is a member of
        return self.queryset.filter(members=user).annotate(
            member_count=Count('members', distinct=True),
            task_count=Count('tasks', filter=Q(tasks__is_active=True), distinct=True),
            active_sprint_count=Count('sprints', filter=Q(sprints__status='active'), distinct=True),
        )

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context['organization'] = getattr(self.request, 'organization', None)
        return context

    @action(detail=True, methods=['get'])
    def summary(self, request, pk=None):
        """Get project summary/dashboard data."""
        project = self.get_object()

        # Task stats
        tasks = project.tasks.filter(is_active=True)
        task_stats = tasks.values('status').annotate(count=Count('id'))
        status_counts = {item['status']: item['count'] for item in task_stats}

        # Priority breakdown
        priority_stats = tasks.values('priority').annotate(count=Count('id'))
        priority_counts = {item['priority']: item['count'] for item in priority_stats}

        # Assignee breakdown
        assignee_stats = tasks.exclude(assignee=None).values('assignee__id', 'assignee__first_name', 'assignee__last_name').annotate(count=Count('id'))

        # Recent activity
        from actstream.models import Action
        recent_activity = Action.objects.filter(
            target_content_type__model='task',
            target_object_id__in=tasks.values_list('id', flat=True)
        ).select_related('actor').order_by('-timestamp')[:20]

        # Upcoming deadlines
        upcoming_deadlines = tasks.filter(
            due_date__gte=timezone.now(),
            due_date__lte=timezone.now() + timezone.timedelta(days=14)
        ).exclude(status__in=[Task.Status.DONE, Task.Status.CLOSED]).order_by('due_date')[:10]

        return Response({
            'project': ProjectSimpleSerializer(project, context={'request': request}).data,
            'task_stats': {
                'total': tasks.count(),
                'by_status': status_counts,
                'by_priority': priority_counts,
            },
            'assignee_stats': list(assignee_stats),
            'upcoming_deadlines': TaskSimpleSerializer(upcoming_deadlines, many=True, context={'request': request}).data,
        })

    @action(detail=True, methods=['post'])
    def archive(self, request, pk=None):
        """Archive project."""
        project = self.get_object()
        if project.owner != request.user and not request.user.is_superuser:
            membership = project.project_memberships.filter(user=request.user, is_active=True).first()
            if not membership or membership.role not in ['owner', 'admin']:
                return Response({'detail': 'Permission denied'}, status=status.HTTP_403_FORBIDDEN)

        project.status = Project.Status.ARCHIVED
        project.archived_at = timezone.now()
        project.archived_by = request.user
        project.save()
        return Response({'detail': 'Project archived'})

    @action(detail=True, methods=['post'])
    def unarchive(self, request, pk=None):
        """Unarchive project."""
        project = self.get_object()
        project.status = Project.Status.ACTIVE
        project.archived_at = None
        project.archived_by = None
        project.save()
        return Response({'detail': 'Project unarchived'})

    @action(detail=True, methods=['get'])
    def members(self, request, pk=None):
        """Get project members."""
        project = self.get_object()
        memberships = project.project_memberships.filter(is_active=True).select_related('user')
        from accounts.serializers import ProjectMembershipSerializer
        serializer = ProjectMembershipSerializer(memberships, many=True, context={'request': request})
        return Response(serializer.data)

    @action(detail=True, methods=['post'])
    def add_member(self, request, pk=None):
        """Add member to project."""
        project = self.get_object()
        from accounts.serializers import ProjectMembershipSerializer
        serializer = ProjectMembershipSerializer(data=request.data, context={'request': request, 'project': project})
        serializer.is_valid(raise_exception=True)
        serializer.save(project=project)
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['get'])
    def components(self, request, pk=None):
        """Get project components."""
        project = self.get_object()
        components = project.components.annotate(task_count=Count('tasks', filter=Q(tasks__is_active=True)))
        serializer = ComponentSerializer(components, many=True, context={'request': request})
        return Response(serializer.data)

    @action(detail=True, methods=['get'])
    def versions(self, request, pk=None):
        """Get project versions."""
        project = self.get_object()
        versions = project.versions.annotate(task_count=Count('tasks', filter=Q(tasks__is_active=True)))
        serializer = VersionSerializer(versions, many=True, context={'request': request})
        return Response(serializer.data)

    @action(detail=True, methods=['get'])
    def labels(self, request, pk=None):
        """Get project labels."""
        project = self.get_object()
        labels = project.labels.annotate(task_count=Count('tasks', filter=Q(tasks__is_active=True)))
        serializer = LabelSerializer(labels, many=True, context={'request': request})
        return Response(serializer.data)

    @action(detail=True, methods=['get'])
    def task_types(self, request, pk=None):
        """Get project task types."""
        project = self.get_object()
        task_types = project.task_types.all()
        serializer = TaskTypeSimpleSerializer(task_types, many=True, context={'request': request})
        return Response(serializer.data)

    @action(detail=True, methods=['get'])
    def workflow(self, request, pk=None):
        """Get project workflow."""
        project = self.get_object()
        workflow = project.organization.workflows.filter(is_default=True).first()
        if workflow:
            serializer = WorkflowSerializer(workflow, context={'request': request})
            return Response(serializer.data)
        return Response({'detail': 'No default workflow found'}, status=status.HTTP_404_NOT_FOUND)


class TaskTypeViewSet(viewsets.ModelViewSet):
    """ViewSet for Task Types."""
    queryset = TaskType.objects.select_related('workflow')
    serializer_class = TaskTypeSerializer
    permission_classes = [IsProjectManager]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ['project', 'category']
    ordering = ['project', 'order']

    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return self.queryset

        project_ids = user.projects.filter(is_active=True).values_list('id', flat=True)
        return self.queryset.filter(project_id__in=project_ids)


class WorkflowViewSet(viewsets.ModelViewSet):
    """ViewSet for Workflows."""
    queryset = Workflow.objects.prefetch_related('statuses')
    serializer_class = WorkflowSerializer
    permission_classes = [IsProjectManager]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ['organization']
    ordering = ['name']

    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return self.queryset

        org_ids = user.organizations.filter(is_active=True).values_list('id', flat=True)
        return self.queryset.filter(organization_id__in=org_ids)


class ComponentViewSet(viewsets.ModelViewSet):
    """ViewSet for Components."""
    queryset = Component.objects.select_related('project', 'lead')
    serializer_class = ComponentSerializer
    permission_classes = [IsProjectMember]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    search_fields = ['name', 'description']
    filterset_fields = ['project']
    ordering = ['project', 'name']

    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return self.queryset

        project_ids = user.projects.filter(is_active=True).values_list('id', flat=True)
        return self.queryset.filter(project_id__in=project_ids)


class VersionViewSet(viewsets.ModelViewSet):
    """ViewSet for Versions."""
    queryset = Version.objects.select_related('project')
    serializer_class = VersionSerializer
    permission_classes = [IsProjectMember]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ['project', 'released', 'archived']
    ordering = ['project', '-order', 'name']

    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return self.queryset

        project_ids = user.projects.filter(is_active=True).values_list('id', flat=True)
        return self.queryset.filter(project_id__in=project_ids)


class LabelViewSet(viewsets.ModelViewSet):
    """ViewSet for Labels."""
    queryset = Label.objects.select_related('project')
    serializer_class = LabelSerializer
    permission_classes = [IsProjectMember]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    search_fields = ['name', 'description']
    filterset_fields = ['project']
    ordering = ['project', 'name']

    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return self.queryset

        project_ids = user.projects.filter(is_active=True).values_list('id', flat=True)
        return self.queryset.filter(project_id__in=project_ids)


class TaskViewSet(viewsets.ModelViewSet):
    """ViewSet for Tasks."""
    queryset = Task.objects.filter(is_active=True).select_related(
        'project', 'task_type', 'assignee', 'reporter', 'parent', 'epic', 'sprint', 'workflow_status'
    ).prefetch_related(
        'components', 'versions', 'fix_versions', 'labels', 'blockers', 'duplicates', 'relates_to',
        'subtasks', 'watchers', 'votes'
    )
    serializer_class = TaskSerializer
    permission_classes = [IsProjectMember]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    search_fields = ['title', 'description', 'key']
    filterset_fields = ['project', 'task_type', 'status', 'priority', 'assignee', 'sprint', 'epic', 'parent']
    ordering_fields = ['created', 'modified', 'priority', 'due_date', 'number', 'status']
    ordering = ['-priority', 'status', 'number']
    parser_classes = [JSONParser, MultiPartParser, FormParser]

    def get_serializer_class(self):
        if self.action == 'list':
            return TaskSimpleSerializer
        elif self.action == 'bulk_update':
            return TaskBulkUpdateSerializer
        return TaskSerializer

    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return self.queryset

        project_ids = user.projects.filter(is_active=True).values_list('id', flat=True)
        qs = self.queryset.filter(project_id__in=project_ids)

        # Apply additional filters from query params
        epic_id = self.request.query_params.get('epic_id')
        if epic_id:
            qs = qs.filter(epic_id=epic_id)

        sprint_id = self.request.query_params.get('sprint_id')
        if sprint_id:
            qs = qs.filter(sprint_id=sprint_id)

        is_subtask = self.request.query_params.get('is_subtask')
        if is_subtask == 'true':
            qs = qs.filter(parent__isnull=False)
        elif is_subtask == 'false':
            qs = qs.filter(parent__isnull=True)

        return qs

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

    @action(detail=False, methods=['post'])
    def bulk_update(self, request):
        """Bulk update tasks."""
        serializer = TaskBulkUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        data = serializer.validated_data
        task_ids = data.pop('task_ids')

        tasks = self.get_queryset().filter(id__in=task_ids)
        updated = 0

        for task in tasks:
            for field, value in data.items():
                if field in ['labels_add', 'labels_remove']:
                    continue
                setattr(task, field, value)
            task.save()
            updated += 1

            # Handle labels
            if 'labels_add' in data:
                task.labels.add(*data['labels_add'])
            if 'labels_remove' in data:
                task.labels.remove(*data['labels_remove'])

        return Response({'updated': updated})

    @action(detail=True, methods=['post'])
    def transition(self, request, pk=None):
        """Transition task status."""
        task = self.get_object()
        new_status = request.data.get('status')

        if not new_status:
            return Response({'detail': 'status required'}, status=status.HTTP_400_BAD_REQUEST)

        # Validate transition
        valid_transitions = self._get_valid_transitions(task.status)
        if new_status not in valid_transitions:
            return Response({'detail': f'Invalid transition from {task.status} to {new_status}'}, status=status.HTTP_400_BAD_REQUEST)

        old_status = task.status
        task.status = new_status

        # Set completed_at if moving to done
        if new_status in [Task.Status.DONE, Task.Status.CLOSED] and old_status not in [Task.Status.DONE, Task.Status.CLOSED]:
            task.completed_at = timezone.now()
        elif old_status in [Task.Status.DONE, Task.Status.CLOSED] and new_status not in [Task.Status.DONE, Task.Status.CLOSED]:
            task.completed_at = None

        task.save(update_fields=['status', 'completed_at', 'modified'])

        # Update project progress
        task.project.update_progress()

        # Send WebSocket event
        from core.utils import send_task_update
        send_task_update(task, 'status_changed', {'old_status': old_status, 'new_status': new_status})

        return Response(TaskSerializer(task, context={'request': request}).data)

    def _get_valid_transitions(self, current_status):
        """Get valid status transitions."""
        transitions = {
            Task.Status.BACKLOG: [Task.Status.TODO, Task.Status.CANCELLED],
            Task.Status.TODO: [Task.Status.IN_PROGRESS, Task.Status.READY, Task.Status.BACKLOG, Task.Status.CANCELLED],
            Task.Status.READY: [Task.Status.IN_PROGRESS, Task.Status.TODO, Task.Status.CANCELLED],
            Task.Status.IN_PROGRESS: [Task.Status.IN_REVIEW, Task.Status.TESTING, Task.Status.TODO, Task.Status.BLOCKED, Task.Status.CANCELLED],
            Task.Status.IN_REVIEW: [Task.Status.TESTING, Task.Status.DONE, Task.Status.IN_PROGRESS, Task.Status.CANCELLED],
            Task.Status.TESTING: [Task.Status.DONE, Task.Status.IN_REVIEW, Task.Status.IN_PROGRESS, Task.Status.CANCELLED],
            Task.Status.DONE: [Task.Status.CLOSED, Task.Status.IN_REVIEW, Task.Status.TESTING],
            Task.Status.CLOSED: [Task.Status.DONE],
            Task.Status.CANCELLED: [Task.Status.BACKLOG, Task.Status.TODO],
            Task.Status.BLOCKED: [Task.Status.IN_PROGRESS, Task.Status.TODO, Task.Status.CANCELLED],
        }
        return transitions.get(current_status, [])

    @action(detail=True, methods=['post'])
    def assign(self, request, pk=None):
        """Assign task to user."""
        task = self.get_object()
        user_id = request.data.get('user_id')

        if user_id:
            from accounts.models import User
            try:
                user = User.objects.get(id=user_id)
                # Check if user is project member
                if not task.project.members.filter(id=user.id).exists():
                    return Response({'detail': 'User is not a member of this project'}, status=status.HTTP_400_BAD_REQUEST)
                task.assignee = user
            except User.DoesNotExist:
                return Response({'detail': 'User not found'}, status=status.HTTP_404_NOT_FOUND)
        else:
            task.assignee = None

        task.save(update_fields=['assignee', 'modified'])

        # Send WebSocket event
        from core.utils import send_task_update
        send_task_update(task, 'assigned', {'assignee': TaskSerializer(task.assignee).data if task.assignee else None})

        return Response(TaskSerializer(task, context={'request': request}).data)

    @action(detail=True, methods=['post'])
    def watch(self, request, pk=None):
        """Watch/unwatch task."""
        task = self.get_object()
        watch, created = TaskWatch.objects.get_or_create(user=request.user, task=task)

        if not created:
            watch.delete()
            return Response({'watching': False})

        return Response({'watching': True})

    @action(detail=True, methods=['post'])
    def vote(self, request, pk=None):
        """Vote on task."""
        task = self.get_object()
        vote_value = request.data.get('vote')

        if vote_value not in [1, -1]:
            return Response({'detail': 'vote must be 1 (up) or -1 (down)'}, status=status.HTTP_400_BAD_REQUEST)

        vote, created = TaskVote.objects.update_or_create(
            user=request.user,
            task=task,
            defaults={'vote': vote_value},
        )

        return Response({'vote': vote.vote, 'score': task.votes.aggregate(total=Sum('vote'))['total'] or 0})

    @action(detail=True, methods=['get'])
    def comments(self, request, pk=None):
        """Get task comments."""
        task = self.get_object()
        comments = task.comments.filter(parent__isnull=True).select_related('created_by', 'edited_by').prefetch_related('mentions')
        serializer = CommentSerializer(comments, many=True, context={'request': request})
        return Response(serializer.data)

    @action(detail=True, methods=['post'])
    def add_comment(self, request, pk=None):
        """Add comment to task."""
        task = self.get_object()
        from django.contrib.contenttypes.models import ContentType
        ct = ContentType.objects.get_for_model(Task)

        data = request.data.copy()
        data['content_type'] = ct.id
        data['object_id'] = task.id

        serializer = CommentSerializer(data=data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        serializer.save()

        return Response(serializer.data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['get'])
    def attachments(self, request, pk=None):
        """Get task attachments."""
        task = self.get_object()
        from django.contrib.contenttypes.models import ContentType
        ct = ContentType.objects.get_for_model(Task)

        attachments = Attachment.objects.filter(content_type=ct, object_id=task.id)
        serializer = AttachmentSerializer(attachments, many=True, context={'request': request})
        return Response(serializer.data)

    @action(detail=True, methods=['post'])
    def upload_attachment(self, request, pk=None):
        """Upload attachment to task."""
        task = self.get_object()
        from django.contrib.contenttypes.models import ContentType
        ct = ContentType.objects.get_for_model(Task)

        data = request.data.copy()
        data['content_type'] = ct.id
        data['object_id'] = task.id

        serializer = AttachmentSerializer(data=data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        serializer.save()

        return Response(serializer.data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['get'])
    def subtasks(self, request, pk=None):
        """Get task subtasks."""
        task = self.get_object()
        subtasks = task.subtasks.filter(is_active=True)
        serializer = TaskSimpleSerializer(subtasks, many=True, context={'request': request})
        return Response(serializer.data)

    @action(detail=True, methods=['post'])
    def create_subtask(self, request, pk=None):
        """Create subtask."""
        task = self.get_object()
        project = task.project

        data = request.data.copy()
        data['project'] = project.id
        data['parent'] = task.id
        data['task_type'] = data.get('task_type') or project.default_task_type_id

        serializer = TaskSerializer(data=data, context={'request': request, 'project': project})
        serializer.is_valid(raise_exception=True)
        serializer.save()

        return Response(serializer.data, status=status.HTTP_201_CREATED)


class CommentViewSet(viewsets.ModelViewSet):
    """ViewSet for Comments."""
    queryset = Comment.objects.select_related('created_by', 'edited_by').prefetch_related('mentions')
    serializer_class = CommentSerializer
    permission_classes = [IsProjectMember]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ['content_type', 'object_id']
    ordering = ['created']

    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return self.queryset

        # Filter comments on objects user has access to
        project_ids = user.projects.filter(is_active=True).values_list('id', flat=True)
        return self.queryset.filter(
            Q(content_type__model='task', object_id__in=Task.objects.filter(project_id__in=project_ids).values_list('id', flat=True)) |
            Q(content_type__model='project', object_id__in=project_ids)
        )


class AttachmentViewSet(viewsets.ModelViewSet):
    """ViewSet for Attachments."""
    queryset = Attachment.objects.select_related('created_by')
    serializer_class = AttachmentSerializer
    permission_classes = [IsProjectMember]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ['content_type', 'object_id']
    ordering = ['-created']
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return self.queryset

        project_ids = user.projects.filter(is_active=True).values_list('id', flat=True)
        return self.queryset.filter(
            Q(content_type__model='task', object_id__in=Task.objects.filter(project_id__in=project_ids).values_list('id', flat=True)) |
            Q(content_type__model='project', object_id__in=project_ids) |
            Q(content_type__model='comment', object_id__in=Comment.objects.filter(content_type__model='task', object_id__in=Task.objects.filter(project_id__in=project_ids).values_list('id', flat=True)).values_list('id', flat=True))
        )


# Import Sum at bottom
from django.db.models import Sum