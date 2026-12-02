"""
Serializers for Projects app.
"""
from rest_framework import serializers
from django.db.models import Count, Q
from django.utils import timezone

from projects.models import (
    Project, TaskType, Workflow, WorkflowStatus, Component, Version,
    Label, Task, Comment, Attachment, TaskWatch, TaskVote
)
from accounts.serializers import UserSimpleSerializer, OrganizationSimpleSerializer


class ProjectSimpleSerializer(serializers.ModelSerializer):
    """Simple project serializer."""
    owner = UserSimpleSerializer(read_only=True)
    organization = OrganizationSimpleSerializer(read_only=True)

    class Meta:
        model = Project
        fields = ['id', 'key', 'name', 'slug', 'description', 'logo', 'methodology', 'visibility', 'status', 'progress', 'start_date', 'end_date', 'owner', 'organization', 'created', 'modified']


class ProjectSerializer(serializers.ModelSerializer):
    """Full project serializer."""
    owner = UserSimpleSerializer(read_only=True)
    organization = OrganizationSimpleSerializer(read_only=True)
    default_task_type = serializers.SerializerMethodField()
    default_assignee = UserSimpleSerializer(read_only=True)
    member_count = serializers.IntegerField(read_only=True)
    task_count = serializers.IntegerField(read_only=True)
    active_sprint_count = serializers.IntegerField(read_only=True)
    user_membership = serializers.SerializerMethodField()
    user_role = serializers.SerializerMethodField()

    class Meta:
        model = Project
        fields = [
            'id', 'key', 'name', 'slug', 'description', 'logo',
            'organization', 'owner', 'methodology', 'visibility',
            'status', 'progress', 'start_date', 'end_date', 'target_date',
            'default_task_type', 'default_assignee',
            'github_repo', 'gitlab_project', 'jira_project_key',
            'member_count', 'task_count', 'active_sprint_count',
            'user_membership', 'user_role',
            'archived_at', 'archived_by',
            'created', 'modified',
        ]
        read_only_fields = ['id', 'key', 'owner', 'organization', 'progress', 'created', 'modified']

    def get_default_task_type(self, obj):
        if obj.default_task_type:
            return TaskTypeSimpleSerializer(obj.default_task_type).data
        return None

    def get_user_membership(self, obj):
        request = self.context.get('request')
        if request and request.user.is_authenticated:
            membership = obj.project_memberships.filter(user=request.user, is_active=True).first()
            if membership:
                from accounts.serializers import ProjectMembershipSerializer
                return ProjectMembershipSerializer(membership, context=self.context).data
        return None

    def get_user_role(self, obj):
        request = self.context.get('request')
        if request and request.user.is_authenticated:
            membership = obj.project_memberships.filter(user=request.user, is_active=True).first()
            return membership.role if membership else None
        return None


class ProjectCreateSerializer(serializers.ModelSerializer):
    """Serializer for creating project."""
    methodology = serializers.ChoiceField(choices=Project.Methodology.choices, default=Project.Methodology.SCRUM)
    visibility = serializers.ChoiceField(choices=Project.Visibility.choices, default=Project.Visibility.PRIVATE)

    class Meta:
        model = Project
        fields = [
            'name', 'slug', 'description', 'logo',
            'methodology', 'visibility',
            'start_date', 'end_date', 'target_date',
            'github_repo', 'gitlab_project', 'jira_project_key',
        ]

    def validate_slug(self, value):
        org = self.context['organization']
        if Project.objects.filter(organization=org, slug=value).exists():
            raise serializers.ValidationError('This slug is already taken in this organization')
        return value

    def create(self, validated_data):
        request = self.context['request']
        org = self.context['organization']

        # Check limits
        if not org.can_create_project():
            raise serializers.ValidationError('Organization has reached project limit')

        project = Project.objects.create(
            organization=org,
            owner=request.user,
            **validated_data,
        )

        # Create owner membership
        from accounts.models import ProjectMembership
        ProjectMembership.objects.create(
            user=request.user,
            project=project,
            role=ProjectMembership.Role.OWNER,
        )

        # Create default workflow
        Workflow.objects.get_or_create(
            organization=org,
            name=f'{project.name} Workflow',
            defaults={'is_default': True, 'created_by': request.user}
        )

        # Create default task types
        self._create_default_task_types(project, request.user)

        return project

    def _create_default_task_types(self, project, user):
        defaults = [
            {'name': 'Epic', 'slug': 'epic', 'category': TaskType.Category.EPIC, 'icon': 'book-open', 'color': '#8b5cf6', 'order': 0},
            {'name': 'Story', 'slug': 'story', 'category': TaskType.Category.STORY, 'icon': 'book', 'color': '#3b82f6', 'order': 1},
            {'name': 'Task', 'slug': 'task', 'category': TaskType.Category.TASK, 'icon': 'check-square', 'color': '#6366f1', 'order': 2, 'is_default': True},
            {'name': 'Bug', 'slug': 'bug', 'category': TaskType.Category.BUG, 'icon': 'bug', 'color': '#ef4444', 'order': 3},
            {'name': 'Spike', 'slug': 'spike', 'category': TaskType.Category.SPIKE, 'icon': 'zap', 'color': '#f59e0b', 'order': 4},
            {'name': 'Chore', 'slug': 'chore', 'category': TaskType.Category.CHORE, 'icon': 'wrench', 'color': '#6b7280', 'order': 5},
        ]

        workflow = Workflow.objects.filter(organization=project.organization, is_default=True).first()

        for i, dt in enumerate(defaults):
            TaskType.objects.create(
                organization=project.organization,
                project=project,
                workflow=workflow,
                created_by=user,
                **dt,
            )


class ProjectUpdateSerializer(serializers.ModelSerializer):
    """Serializer for updating project."""
    class Meta:
        model = Project
        fields = [
            'name', 'description', 'logo', 'methodology', 'visibility',
            'status', 'start_date', 'end_date', 'target_date',
            'default_task_type', 'default_assignee',
            'github_repo', 'gitlab_project', 'jira_project_key',
        ]


class TaskTypeSerializer(serializers.ModelSerializer):
    """Task type serializer."""
    workflow = serializers.SerializerMethodField()

    class Meta:
        model = TaskType
        fields = '__all__'
        read_only_fields = ['id', 'organization', 'project', 'created', 'modified']

    def get_workflow(self, obj):
        if obj.workflow:
            return {'id': str(obj.workflow.id), 'name': obj.workflow.name}
        return None


class TaskTypeSimpleSerializer(serializers.ModelSerializer):
    """Simple task type serializer."""
    class Meta:
        model = TaskType
        fields = ['id', 'name', 'slug', 'category', 'icon', 'color']


class WorkflowSerializer(serializers.ModelSerializer):
    """Workflow serializer."""
    statuses = serializers.SerializerMethodField()

    class Meta:
        model = Workflow
        fields = '__all__'
        read_only_fields = ['id', 'organization', 'created_by', 'created', 'modified']

    def get_statuses(self, obj):
        return WorkflowStatusSerializer(obj.statuses.all(), many=True).data


class WorkflowStatusSerializer(serializers.ModelSerializer):
    """Workflow status serializer."""
    class Meta:
        model = WorkflowStatus
        fields = '__all__'
        read_only_fields = ['id', 'workflow', 'created', 'modified']


class ComponentSerializer(serializers.ModelSerializer):
    """Component serializer."""
    lead = UserSimpleSerializer(read_only=True)
    task_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = Component
        fields = '__all__'
        read_only_fields = ['id', 'project', 'created', 'modified']


class VersionSerializer(serializers.ModelSerializer):
    """Version serializer."""
    task_count = serializers.IntegerField(read_only=True)
    is_overdue = serializers.BooleanField(read_only=True)

    class Meta:
        model = Version
        fields = '__all__'
        read_only_fields = ['id', 'project', 'created', 'modified']


class LabelSerializer(serializers.ModelSerializer):
    """Label serializer."""
    task_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = Label
        fields = '__all__'
        read_only_fields = ['id', 'project', 'created', 'modified']


class TaskSerializer(serializers.ModelSerializer):
    """Full task serializer."""
    project = ProjectSimpleSerializer(read_only=True)
    task_type = TaskTypeSimpleSerializer(read_only=True)
    task_type_id = serializers.UUIDField(write_only=True, required=False, allow_null=True)
    assignee = UserSimpleSerializer(read_only=True)
    assignee_id = serializers.UUIDField(write_only=True, required=False, allow_null=True)
    reporter = UserSimpleSerializer(read_only=True)
    parent = serializers.SerializerMethodField()
    parent_id = serializers.UUIDField(write_only=True, required=False, allow_null=True)
    epic = serializers.SerializerMethodField()
    epic_id = serializers.UUIDField(write_only=True, required=False, allow_null=True)
    sprint = serializers.SerializerMethodField()
    sprint_id = serializers.UUIDField(write_only=True, required=False, allow_null=True)
    components = ComponentSerializer(many=True, read_only=True)
    component_ids = serializers.ListField(child=serializers.UUIDField(), write_only=True, required=False)
    versions = VersionSerializer(many=True, read_only=True)
    version_ids = serializers.ListField(child=serializers.UUIDField(), write_only=True, required=False)
    fix_versions = VersionSerializer(many=True, read_only=True)
    fix_version_ids = serializers.ListField(child=serializers.UUIDField(), write_only=True, required=False)
    labels = LabelSerializer(many=True, read_only=True)
    label_ids = serializers.ListField(child=serializers.UUIDField(), write_only=True, required=False)
    workflow_status = WorkflowStatusSerializer(read_only=True)
    workflow_status_id = serializers.UUIDField(write_only=True, required=False, allow_null=True)

    # Computed fields
    subtask_count = serializers.IntegerField(read_only=True)
    completed_subtask_count = serializers.IntegerField(read_only=True)
    subtask_progress = serializers.FloatField(read_only=True)
    is_overdue = serializers.BooleanField(read_only=True)
    is_blocked = serializers.BooleanField(read_only=True)
    comment_count = serializers.IntegerField(read_only=True)
    attachment_count = serializers.IntegerField(read_only=True)
    watcher_count = serializers.IntegerField(read_only=True)
    vote_score = serializers.IntegerField(read_only=True)
    user_vote = serializers.SerializerMethodField()
    user_watching = serializers.SerializerMethodField()

    class Meta:
        model = Task
        fields = [
            'id', 'key', 'number', 'project', 'title', 'description',
            'task_type', 'task_type_id', 'task_type_name',
            'parent', 'parent_id', 'epic', 'epic_id',
            'assignee', 'assignee_id', 'reporter',
            'sprint', 'sprint_id', 'story_points',
            'original_estimate', 'remaining_estimate', 'time_spent',
            'due_date', 'start_date', 'completed_at',
            'status', 'workflow_status', 'workflow_status_id',
            'priority',
            'components', 'component_ids', 'versions', 'version_ids', 'fix_versions', 'fix_version_ids',
            'labels', 'label_ids',
            'blockers', 'duplicates', 'relates_to',
            'custom_fields',
            'github_issue_number', 'gitlab_issue_iid', 'jira_issue_key',
            'subtask_count', 'completed_subtask_count', 'subtask_progress',
            'is_overdue', 'is_blocked',
            'comment_count', 'attachment_count', 'watcher_count', 'vote_score',
            'user_vote', 'user_watching',
            'created', 'modified', 'created_by', 'updated_by',
        ]
        read_only_fields = ['id', 'key', 'number', 'project', 'reporter', 'created', 'modified', 'created_by', 'updated_by']

    def get_parent(self, obj):
        if obj.parent:
            return {'id': str(obj.parent.id), 'key': obj.parent.key, 'title': obj.parent.title}
        return None

    def get_epic(self, obj):
        if obj.epic:
            return {'id': str(obj.epic.id), 'key': obj.epic.key, 'title': obj.epic.title}
        return None

    def get_sprint(self, obj):
        if obj.sprint:
            from agile.serializers import SprintSimpleSerializer
            return SprintSimpleSerializer(obj.sprint).data
        return None

    def get_user_vote(self, obj):
        request = self.context.get('request')
        if request and request.user.is_authenticated:
            vote = obj.votes.filter(user=request.user).first()
            return vote.vote if vote else 0
        return 0

    def get_user_watching(self, obj):
        request = self.context.get('request')
        if request and request.user.is_authenticated:
            return obj.watchers.filter(user=request.user).exists()
        return False

    def create(self, validated_data):
        # Handle many-to-many fields
        component_ids = validated_data.pop('component_ids', [])
        version_ids = validated_data.pop('version_ids', [])
        fix_version_ids = validated_data.pop('fix_version_ids', [])
        label_ids = validated_data.pop('label_ids', [])

        request = self.context['request']
        project = self.context['project']

        validated_data['project'] = project
        validated_data['reporter'] = request.user

        task = Task.objects.create(**validated_data)

        if component_ids:
            task.components.set(component_ids)
        if version_ids:
            task.versions.set(version_ids)
        if fix_version_ids:
            task.fix_versions.set(fix_version_ids)
        if label_ids:
            task.labels.set(label_ids)

        return task

    def update(self, instance, validated_data):
        # Handle many-to-many fields
        component_ids = validated_data.pop('component_ids', None)
        version_ids = validated_data.pop('version_ids', None)
        fix_version_ids = validated_data.pop('fix_version_ids', None)
        label_ids = validated_data.pop('label_ids', None)

        task = super().update(instance, validated_data)

        if component_ids is not None:
            task.components.set(component_ids)
        if version_ids is not None:
            task.versions.set(version_ids)
        if fix_version_ids is not None:
            task.fix_versions.set(fix_version_ids)
        if label_ids is not None:
            task.labels.set(label_ids)

        return task


class TaskSimpleSerializer(serializers.ModelSerializer):
    """Simple task serializer for lists."""
    task_type = TaskTypeSimpleSerializer(read_only=True)
    assignee = UserSimpleSerializer(read_only=True)
    sprint = serializers.SerializerMethodField()
    labels = LabelSerializer(many=True, read_only=True)
    subtask_progress = serializers.FloatField(read_only=True)
    is_overdue = serializers.BooleanField(read_only=True)

    class Meta:
        model = Task
        fields = [
            'id', 'key', 'number', 'title', 'task_type', 'assignee',
            'sprint', 'story_points', 'status', 'priority',
            'due_date', 'labels', 'subtask_progress', 'is_overdue',
            'created', 'modified',
        ]

    def get_sprint(self, obj):
        if obj.sprint:
            return {'id': str(obj.sprint.id), 'name': obj.sprint.name, 'goal': obj.sprint.goal}
        return None


class TaskBulkUpdateSerializer(serializers.Serializer):
    """Serializer for bulk task updates."""
    task_ids = serializers.ListField(child=serializers.UUIDField())
    status = serializers.ChoiceField(choices=Task.Status.choices, required=False)
    assignee_id = serializers.UUIDField(required=False, allow_null=True)
    sprint_id = serializers.UUIDField(required=False, allow_null=True)
    priority = serializers.ChoiceField(choices=Task.Priority.choices, required=False)
    labels_add = serializers.ListField(child=serializers.UUIDField(), required=False)
    labels_remove = serializers.ListField(child=serializers.UUIDField(), required=False)
    component_ids = serializers.ListField(child=serializers.UUIDField(), required=False)


class CommentSerializer(serializers.ModelSerializer):
    """Comment serializer."""
    created_by = UserSimpleSerializer(read_only=True)
    edited_by = UserSimpleSerializer(read_only=True)
    mentions = UserSimpleSerializer(many=True, read_only=True)
    mention_ids = serializers.ListField(child=serializers.UUIDField(), write_only=True, required=False)
    replies = serializers.SerializerMethodField()
    reply_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = Comment
        fields = [
            'id', 'content', 'content_html',
            'content_type', 'object_id',
            'parent', 'replies', 'reply_count',
            'mentions', 'mention_ids',
            'reactions', 'edited_at', 'edited_by',
            'created', 'modified', 'created_by',
        ]
        read_only_fields = ['id', 'content_html', 'edited_at', 'edited_by', 'created', 'modified', 'created_by']

    def get_replies(self, obj):
        replies = obj.replies.all()[:3]  # Limit nested replies
        return CommentSerializer(replies, many=True, context=self.context).data

    def create(self, validated_data):
        mention_ids = validated_data.pop('mention_ids', [])
        request = self.context['request']

        validated_data['created_by'] = request.user
        comment = Comment.objects.create(**validated_data)

        if mention_ids:
            from accounts.models import User
            users = User.objects.filter(id__in=mention_ids)
            comment.mentions.set(users)

            # Send notifications
            for user in users:
                from notifications.models import Notification
                Notification.objects.create(
                    recipient=user,
                    actor=request.user,
                    verb='mentioned you in a comment',
                    target=comment,
                )

        return comment


class AttachmentSerializer(serializers.ModelSerializer):
    """Attachment serializer."""
    created_by = UserSimpleSerializer(read_only=True)
    download_url = serializers.SerializerMethodField()

    class Meta:
        model = Attachment
        fields = [
            'id', 'file', 'filename', 'file_size', 'mime_type',
            'checksum', 'description', 'download_url',
            'content_type', 'object_id',
            'created', 'created_by',
        ]
        read_only_fields = ['id', 'filename', 'file_size', 'mime_type', 'checksum', 'created', 'created_by']

    def get_download_url(self, obj):
        request = self.context.get('request')
        if request:
            return request.build_absolute_uri(obj.file.url)
        return obj.file.url

    def create(self, validated_data):
        request = self.context['request']
        validated_data['created_by'] = request.user
        return super().create(validated_data)


class TaskWatchSerializer(serializers.ModelSerializer):
    """Task watch serializer."""
    user = UserSimpleSerializer(read_only=True)

    class Meta:
        model = TaskWatch
        fields = '__all__'
        read_only_fields = ['id', 'user', 'created']


class TaskVoteSerializer(serializers.ModelSerializer):
    """Task vote serializer."""
    user = UserSimpleSerializer(read_only=True)

    class Meta:
        model = TaskVote
        fields = '__all__'
        read_only_fields = ['id', 'user', 'created']