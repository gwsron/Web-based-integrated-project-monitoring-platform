"""
API Serializers for Project Monitor.
"""
from rest_framework import serializers
from projects.models import Project, ProjectMember, Milestone, ProjectFile, ProjectActivity
from tasks.models import Task, TaskComment, TaskAttachment, TimeEntry, Tag, KanbanBoard, KanbanColumn, TaskDependency
from teams.models import User, Team, Membership, Notification, NotificationPreference
from analytics.models import Report, Metric, Dashboard, Widget, AnalyticsEvent, ProjectSnapshot
from dashboard.models import ThreeDScene, ThreeDObject, ThreeDDataSource, ThreeDViewState, ThreeDExport


# User Serializers
class UserSerializer(serializers.ModelSerializer):
    avatar_url = serializers.SerializerMethodField()
    initials = serializers.CharField(read_only=True)
    
    class Meta:
        model = User
        fields = [
            'id', 'username', 'email', 'first_name', 'last_name',
            'full_name', 'avatar', 'avatar_url', 'initials',
            'bio', 'phone', 'timezone', 'language',
            'is_online', 'last_seen', 'status_message',
            'dashboard_theme', 'date_joined',
        ]
        read_only_fields = ['id', 'date_joined', 'full_name', 'initials']
    
    def get_avatar_url(self, obj):
        if obj.avatar:
            request = self.context.get('request')
            if request:
                return request.build_absolute_uri(obj.avatar.url)
        return None


class UserDetailSerializer(UserSerializer):
    projects_count = serializers.IntegerField(read_only=True)
    teams_count = serializers.IntegerField(read_only=True)
    
    class Meta(UserSerializer.Meta):
        fields = UserSerializer.Meta.fields + ['projects_count', 'teams_count']


# Team Serializers
class MembershipSerializer(serializers.ModelSerializer):
    user = UserSerializer(read_only=True)
    user_id = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.all(), source='user', write_only=True
    )
    added_by = UserSerializer(read_only=True)
    
    class Meta:
        model = Membership
        fields = ['id', 'user', 'user_id', 'role', 'added_by', 'joined_at', 'is_active']
        read_only_fields = ['id', 'added_by', 'joined_at']


class TeamSerializer(serializers.ModelSerializer):
    owner = UserSerializer(read_only=True)
    member_count = serializers.IntegerField(read_only=True)
    project_count = serializers.IntegerField(read_only=True)
    memberships = MembershipSerializer(many=True, read_only=True)
    logo_url = serializers.SerializerMethodField()
    
    class Meta:
        model = Team
        fields = [
            'id', 'name', 'slug', 'description', 'logo', 'logo_url',
            'owner', 'is_public', 'allow_member_invites', 'default_member_role',
            'primary_color', 'secondary_color', 'enable_3d_view',
            'member_count', 'project_count', 'memberships',
            'created_at', 'updated_at',
        ]
        read_only_fields = ['id', 'owner', 'created_at', 'updated_at']
    
    def get_logo_url(self, obj):
        if obj.logo:
            request = self.context.get('request')
            if request:
                return request.build_absolute_uri(obj.logo.url)
        return None


class TeamCreateSerializer(TeamSerializer):
    class Meta(TeamSerializer.Meta):
        read_only_fields = ['id', 'owner', 'created_at', 'updated_at', 'member_count', 'project_count']


# Project Serializers
class ProjectMemberSerializer(serializers.ModelSerializer):
    user = UserSerializer(read_only=True)
    user_id = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.all(), source='user', write_only=True
    )
    added_by = UserSerializer(read_only=True)
    
    class Meta:
        model = ProjectMember
        fields = [
            'id', 'user', 'user_id', 'role',
            'can_create_tasks', 'can_edit_tasks', 'can_delete_tasks',
            'can_manage_members', 'can_manage_project', 'can_view_reports', 'can_export_data',
            'added_by', 'joined_at', 'is_active',
        ]
        read_only_fields = ['id', 'added_by', 'joined_at']


class MilestoneSerializer(serializers.ModelSerializer):
    project = serializers.PrimaryKeyRelatedField(read_only=True)
    tasks_count = serializers.IntegerField(read_only=True)
    completed_tasks_count = serializers.IntegerField(read_only=True)
    progress_percentage = serializers.FloatField(read_only=True)
    is_overdue = serializers.BooleanField(read_only=True)
    
    class Meta:
        model = Milestone
        fields = [
            'id', 'project', 'name', 'description',
            'start_date', 'due_date', 'completed_at',
            'is_completed', 'color', 'position_3d',
            'tasks_count', 'completed_tasks_count',
            'progress_percentage', 'is_overdue',
            'created_at', 'updated_at',
        ]
        read_only_fields = ['id', 'completed_at', 'created_at', 'updated_at']


class ProjectFileSerializer(serializers.ModelSerializer):
    uploaded_by = UserSerializer(read_only=True)
    file_url = serializers.SerializerMethodField()
    file_size_human = serializers.CharField(read_only=True)
    
    class Meta:
        model = ProjectFile
        fields = ['id', 'file', 'file_url', 'name', 'description', 'uploaded_by', 'file_size', 'file_size_human', 'mime_type', 'created_at']
        read_only_fields = ['id', 'file_size', 'mime_type', 'created_at']
    
    def get_file_url(self, obj):
        if obj.file:
            request = self.context.get('request')
            if request:
                return request.build_absolute_uri(obj.file.url)
        return None


class ProjectActivitySerializer(serializers.ModelSerializer):
    user = UserSerializer(read_only=True)
    
    class Meta:
        model = ProjectActivity
        fields = [
            'id', 'activity_type', 'title', 'description',
            'user', 'related_task', 'related_milestone',
            'metadata', 'created_at',
        ]
        read_only_fields = ['id', 'created_at']


class ProjectSerializer(serializers.ModelSerializer):
    owner = UserSerializer(read_only=True)
    team = TeamSerializer(read_only=True)
    team_id = serializers.PrimaryKeyRelatedField(
        queryset=Team.objects.all(), source='team', write_only=True, required=False, allow_null=True
    )
    members = ProjectMemberSerializer(many=True, read_only=True)
    milestones = MilestoneSerializer(many=True, read_only=True)
    files = ProjectFileSerializer(many=True, read_only=True)
    activities = ProjectActivitySerializer(many=True, read_only=True)
    task_count = serializers.IntegerField(read_only=True)
    completed_task_count = serializers.IntegerField(read_only=True)
    member_count = serializers.IntegerField(read_only=True)
    progress_percentage = serializers.FloatField(read_only=True)
    is_overdue = serializers.BooleanField(read_only=True)
    days_remaining = serializers.IntegerField(read_only=True)
    
    class Meta:
        model = Project
        fields = [
            'id', 'name', 'slug', 'key', 'description',
            'owner', 'team', 'team_id',
            'status', 'visibility', 'is_active',
            'start_date', 'end_date', 'estimated_hours',
            'primary_color', 'secondary_color', 'enable_3d_view',
            'allow_task_creation', 'allow_time_tracking',
            'members', 'milestones', 'files', 'activities',
            'task_count', 'completed_task_count', 'member_count',
            'progress_percentage', 'is_overdue', 'days_remaining',
            'created_at', 'updated_at', 'completed_at',
        ]
        read_only_fields = [
            'id', 'owner', 'task_count', 'completed_task_count',
            'member_count', 'progress_percentage', 'is_overdue',
            'days_remaining', 'created_at', 'updated_at', 'completed_at',
        ]


class ProjectListSerializer(serializers.ModelSerializer):
    owner = UserSerializer(read_only=True)
    task_count = serializers.IntegerField(read_only=True)
    completed_task_count = serializers.IntegerField(read_only=True)
    member_count = serializers.IntegerField(read_only=True)
    progress_percentage = serializers.FloatField(read_only=True)
    
    class Meta:
        model = Project
        fields = [
            'id', 'name', 'slug', 'key', 'description',
            'owner', 'status', 'visibility', 'is_active',
            'start_date', 'end_date',
            'primary_color', 'secondary_color',
            'task_count', 'completed_task_count', 'member_count',
            'progress_percentage', 'created_at', 'updated_at',
        ]


# Task Serializers
class TagSerializer(serializers.ModelSerializer):
    class Meta:
        model = Tag
        fields = ['id', 'name', 'color', 'description', 'created_at']
        read_only_fields = ['id', 'created_at']


class TaskCommentSerializer(serializers.ModelSerializer):
    author = UserSerializer(read_only=True)
    mentions = UserSerializer(many=True, read_only=True)
    replies_count = serializers.IntegerField(read_only=True)
    
    class Meta:
        model = TaskComment
        fields = [
            'id', 'task', 'author', 'content', 'parent',
            'mentions', 'is_system', 'replies_count',
            'created_at', 'updated_at',
        ]
        read_only_fields = ['id', 'author', 'is_system', 'created_at', 'updated_at']


class TaskAttachmentSerializer(serializers.ModelSerializer):
    uploaded_by = UserSerializer(read_only=True)
    file_url = serializers.SerializerMethodField()
    file_size_human = serializers.CharField(read_only=True)
    
    class Meta:
        model = TaskAttachment
        fields = ['id', 'file', 'file_url', 'name', 'description', 'uploaded_by', 'file_size', 'file_size_human', 'mime_type', 'created_at']
        read_only_fields = ['id', 'file_size', 'mime_type', 'created_at']
    
    def get_file_url(self, obj):
        if obj.file:
            request = self.context.get('request')
            if request:
                return request.build_absolute_uri(obj.file.url)
        return None


class TimeEntrySerializer(serializers.ModelSerializer):
    user = UserSerializer(read_only=True)
    
    class Meta:
        model = TimeEntry
        fields = ['id', 'task', 'user', 'date', 'hours', 'description', 'is_billable', 'hourly_rate', 'created_at', 'updated_at']
        read_only_fields = ['id', 'user', 'created_at', 'updated_at']


class TaskDependencySerializer(serializers.ModelSerializer):
    from_task = serializers.PrimaryKeyRelatedField(read_only=True)
    to_task = serializers.PrimaryKeyRelatedField(read_only=True)
    
    class Meta:
        model = TaskDependency
        fields = ['id', 'from_task', 'to_task', 'dependency_type', 'created_at', 'created_by']
        read_only_fields = ['id', 'created_at']


class KanbanColumnSerializer(serializers.ModelSerializer):
    task_count = serializers.IntegerField(read_only=True)
    is_wip_exceeded = serializers.BooleanField(read_only=True)
    
    class Meta:
        model = KanbanColumn
        fields = ['id', 'board', 'name', 'order', 'color', 'status', 'wip_limit', 'is_collapsed', 'auto_assign', 'task_count', 'is_wip_exceeded', 'created_at', 'updated_at']
        read_only_fields = ['id', 'board', 'created_at', 'updated_at']


class KanbanBoardSerializer(serializers.ModelSerializer):
    project = serializers.PrimaryKeyRelatedField(read_only=True)
    columns = KanbanColumnSerializer(many=True, read_only=True)
    
    class Meta:
        model = KanbanBoard
        fields = [
            'id', 'project', 'name', 'description', 'is_default',
            'show_task_numbers', 'show_assignee_avatars', 'show_priority',
            'show_tags', 'show_due_dates', 'show_time_tracking',
            'enable_3d_view', 'camera_position',
            'columns', 'created_at', 'updated_at',
        ]
        read_only_fields = ['id', 'project', 'created_at', 'updated_at']


class TaskSerializer(serializers.ModelSerializer):
    assignee = UserSerializer(read_only=True)
    assignee_id = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.all(), source='assignee', write_only=True, required=False, allow_null=True
    )
    created_by = UserSerializer(read_only=True)
    project = ProjectListSerializer(read_only=True)
    project_id = serializers.PrimaryKeyRelatedField(
        queryset=Project.objects.all(), source='project', write_only=True
    )
    milestone = MilestoneSerializer(read_only=True)
    milestone_id = serializers.PrimaryKeyRelatedField(
        queryset=Milestone.objects.all(), source='milestone', write_only=True, required=False, allow_null=True
    )
    parent = serializers.PrimaryKeyRelatedField(
        queryset=Task.objects.all(), required=False, allow_null=True
    )
    board = KanbanBoardSerializer(read_only=True)
    board_id = serializers.PrimaryKeyRelatedField(
        queryset=KanbanBoard.objects.all(), source='board', write_only=True, required=False, allow_null=True
    )
    column = KanbanColumnSerializer(read_only=True)
    column_id = serializers.PrimaryKeyRelatedField(
        queryset=KanbanColumn.objects.all(), source='column', write_only=True, required=False, allow_null=True
    )
    tags = TagSerializer(many=True, read_only=True)
    tag_ids = serializers.PrimaryKeyRelatedField(
        queryset=Tag.objects.all(), source='tags', write_only=True, many=True, required=False
    )
    subtasks = serializers.PrimaryKeyRelatedField(many=True, read_only=True)
    comments = TaskCommentSerializer(many=True, read_only=True)
    attachments = TaskAttachmentSerializer(many=True, read_only=True)
    time_entries = TimeEntrySerializer(many=True, read_only=True)
    dependencies = TaskDependencySerializer(many=True, read_only=True)
    dependents = TaskDependencySerializer(many=True, read_only=True)
    
    task_key = serializers.CharField(read_only=True)
    is_overdue = serializers.BooleanField(read_only=True)
    days_until_due = serializers.IntegerField(read_only=True)
    subtask_count = serializers.IntegerField(read_only=True)
    completed_subtask_count = serializers.IntegerField(read_only=True)
    subtask_progress = serializers.FloatField(read_only=True)
    time_spent_percentage = serializers.FloatField(read_only=True)
    
    class Meta:
        model = Task
        fields = [
            'id', 'project', 'project_id', 'title', 'description', 'task_type',
            'task_number', 'task_key', 'status', 'priority',
            'assignee', 'assignee_id', 'created_by',
            'milestone', 'milestone_id', 'parent',
            'board', 'board_id', 'column', 'column_id', 'position',
            'start_date', 'due_date', 'completed_at',
            'estimated_hours', 'logged_hours', 'remaining_hours', 'progress',
            'tags', 'tag_ids', 'is_blocked', 'block_reason',
            'subtasks', 'comments', 'attachments', 'time_entries',
            'dependencies', 'dependents',
            'task_key', 'is_overdue', 'days_until_due',
            'subtask_count', 'completed_subtask_count',
            'subtask_progress', 'time_spent_percentage',
            'position_3d', 'color_3d',
            'created_at', 'updated_at',
        ]
        read_only_fields = [
            'id', 'task_number', 'task_key', 'created_by', 'logged_hours',
            'remaining_hours', 'completed_at', 'subtasks', 'comments',
            'attachments', 'time_entries', 'dependencies', 'dependents',
            'task_key', 'is_overdue', 'days_until_due',
            'subtask_count', 'completed_subtask_count',
            'subtask_progress', 'time_spent_percentage',
            'created_at', 'updated_at',
        ]


class TaskListSerializer(serializers.ModelSerializer):
    """Lightweight serializer for task lists."""
    assignee = UserSerializer(read_only=True)
    project = ProjectListSerializer(read_only=True)
    tags = TagSerializer(many=True, read_only=True)
    task_key = serializers.CharField(read_only=True)
    is_overdue = serializers.BooleanField(read_only=True)
    
    class Meta:
        model = Task
        fields = [
            'id', 'project', 'title', 'task_key', 'status', 'priority',
            'assignee', 'due_date', 'progress', 'tags',
            'task_key', 'is_overdue', 'created_at', 'updated_at',
        ]


# Notification Serializers
class NotificationSerializer(serializers.ModelSerializer):
    sender = UserSerializer(read_only=True)
    related_project = ProjectListSerializer(read_only=True)
    related_task = TaskListSerializer(read_only=True)
    related_team = TeamSerializer(read_only=True)
    
    class Meta:
        model = Notification
        fields = [
            'id', 'notification_type', 'title', 'message',
            'sender', 'action_url', 'action_text',
            'related_project', 'related_task', 'related_team',
            'is_read', 'read_at', 'created_at',
        ]
        read_only_fields = ['id', 'created_at']


class NotificationPreferenceSerializer(serializers.ModelSerializer):
    class Meta:
        model = NotificationPreference
        fields = [
            'email_task_assigned', 'email_task_updated', 'email_task_comment',
            'email_project_invite', 'email_team_invite', 'email_mentions', 'email_weekly_digest',
            'push_task_assigned', 'push_task_updated', 'push_task_comment',
            'push_project_invite', 'push_team_invite', 'push_mentions',
        ]


# Analytics Serializers
class MetricSerializer(serializers.ModelSerializer):
    class Meta:
        model = Metric
        fields = [
            'id', 'name', 'description', 'metric_type', 'model_name',
            'field_name', 'filter_conditions', 'group_by_field',
            'format_string', 'unit', 'precision', 'color', 'icon',
            'visualization_3d', 'is_active', 'is_system',
            'created_at', 'updated_at',
        ]
        read_only_fields = ['id', 'created_at', 'updated_at']


class WidgetSerializer(serializers.ModelSerializer):
    metric = MetricSerializer(read_only=True)
    metric_id = serializers.PrimaryKeyRelatedField(
        queryset=Metric.objects.all(), source='metric', write_only=True, required=False, allow_null=True
    )
    
    class Meta:
        model = Widget
        fields = [
            'id', 'dashboard', 'name', 'widget_type', 'metric', 'metric_id',
            'data_source', 'size', 'position', 'chart_config', 'color_scheme',
            'show_legend', 'show_tooltip', 'animation_enabled',
            'enable_3d', 'camera_config', 'auto_refresh', 'refresh_interval',
            'is_active', 'order', 'created_at', 'updated_at',
        ]
        read_only_fields = ['id', 'created_at', 'updated_at']


class DashboardSerializer(serializers.ModelSerializer):
    owner = UserSerializer(read_only=True)
    project = ProjectListSerializer(read_only=True)
    project_id = serializers.PrimaryKeyRelatedField(
        queryset=Project.objects.all(), source='project', write_only=True, required=False, allow_null=True
    )
    team = TeamSerializer(read_only=True)
    team_id = serializers.PrimaryKeyRelatedField(
        queryset=Team.objects.all(), source='team', write_only=True, required=False, allow_null=True
    )
    widgets = WidgetSerializer(many=True, read_only=True)
    
    class Meta:
        model = Dashboard
        fields = [
            'id', 'name', 'description', 'owner', 'project', 'project_id',
            'team', 'team_id', 'is_default', 'is_public',
            'layout', 'theme', 'enable_3d', 'camera_position', 'background_3d',
            'widgets', 'created_at', 'updated_at',
        ]
        read_only_fields = ['id', 'owner', 'created_at', 'updated_at']


class ReportSerializer(serializers.ModelSerializer):
    owner = UserSerializer(read_only=True)
    project = ProjectListSerializer(read_only=True)
    project_id = serializers.PrimaryKeyRelatedField(
        queryset=Project.objects.all(), source='project', write_only=True, required=False, allow_null=True
    )
    team = TeamSerializer(read_only=True)
    team_id = serializers.PrimaryKeyRelatedField(
        queryset=Team.objects.all(), source='team', write_only=True, required=False, allow_null=True
    )
    
    class Meta:
        model = Report
        fields = [
            'id', 'name', 'description', 'report_type', 'owner',
            'project', 'project_id', 'team', 'team_id',
            'filters', 'date_range', 'group_by', 'metrics',
            'is_public', 'is_scheduled', 'schedule_frequency',
            'schedule_recipients', 'last_generated', 'next_generation',
            'default_format', 'created_at', 'updated_at',
        ]
        read_only_fields = ['id', 'owner', 'created_at', 'updated_at']


# 3D Serializers
class ThreeDObjectSerializer(serializers.ModelSerializer):
    class Meta:
        model = ThreeDObject
        fields = [
            'id', 'name', 'object_type', 'geometry_config',
            'material_type', 'material_config',
            'position', 'rotation', 'scale',
            'animation_config', 'is_clickable', 'click_action',
            'hover_config', 'data_field', 'data_mapping',
            'tags', 'is_template', 'created_at', 'updated_at',
        ]
        read_only_fields = ['id', 'created_at', 'updated_at']


class ThreeDDataSourceSerializer(serializers.ModelSerializer):
    class Meta:
        model = ThreeDDataSource
        fields = [
            'id', 'name', 'source_type', 'model_path',
            'queryset_filters', 'queryset_annotations', 'queryset_order_by',
            'api_url', 'api_method', 'api_headers', 'api_params',
            'transform_script', 'output_format',
            'cache_enabled', 'cache_ttl',
            'realtime_enabled', 'websocket_channel',
            'is_active', 'created_at', 'updated_at',
        ]
        read_only_fields = ['id', 'created_at', 'updated_at']


class ThreeDSceneSerializer(serializers.ModelSerializer):
    owner = UserSerializer(read_only=True)
    project = ProjectListSerializer(read_only=True)
    project_id = serializers.PrimaryKeyRelatedField(
        queryset=Project.objects.all(), source='project', write_only=True, required=False, allow_null=True
    )
    
    class Meta:
        model = ThreeDScene
        fields = [
            'id', 'name', 'description', 'scene_type', 'owner',
            'project', 'project_id',
            'scene_config', 'camera_config', 'renderer_config', 'objects_config',
            'animation_config', 'auto_rotate', 'rotation_speed',
            'enable_controls', 'enable_selection', 'enable_hover',
            'max_objects', 'lod_enabled', 'frustum_culling',
            'is_public', 'is_template', 'created_at', 'updated_at',
        ]
        read_only_fields = ['id', 'owner', 'created_at', 'updated_at']


class ThreeDViewStateSerializer(serializers.ModelSerializer):
    user = UserSerializer(read_only=True)
    scene = ThreeDSceneSerializer(read_only=True)
    
    class Meta:
        model = ThreeDViewState
        fields = [
            'id', 'user', 'scene', 'name', 'description',
            'camera_position', 'camera_target', 'camera_zoom',
            'active_filters', 'visible_layers', 'selected_objects',
            'is_default', 'created_at', 'updated_at',
        ]
        read_only_fields = ['id', 'user', 'created_at', 'updated_at']


class ThreeDExportSerializer(serializers.ModelSerializer):
    user = UserSerializer(read_only=True)
    scene = ThreeDSceneSerializer(read_only=True)
    
    class Meta:
        model = ThreeDExport
        fields = [
            'id', 'scene', 'user', 'export_type',
            'file', 'file_size', 'width', 'height', 'quality',
            'duration', 'fps', 'status', 'error_message',
            'completed_at', 'created_at',
        ]
        read_only_fields = ['id', 'file_size', 'status', 'error_message', 'completed_at', 'created_at']


class AnalyticsEventSerializer(serializers.ModelSerializer):
    user = UserSerializer(read_only=True)
    project = ProjectListSerializer(read_only=True)
    task = TaskListSerializer(read_only=True)
    dashboard = DashboardSerializer(read_only=True)
    
    class Meta:
        model = AnalyticsEvent
        fields = [
            'id', 'user', 'session_id', 'event_type', 'event_name',
            'project', 'task', 'dashboard', 'properties',
            'ip_address', 'user_agent', 'referrer', 'url',
            'created_at',
        ]
        read_only_fields = ['id', 'created_at']


class ProjectSnapshotSerializer(serializers.ModelSerializer):
    project = ProjectListSerializer(read_only=True)
    
    class Meta:
        model = ProjectSnapshot
        fields = [
            'id', 'project', 'date',
            'total_tasks', 'completed_tasks', 'in_progress_tasks', 'overdue_tasks',
            'total_estimated_hours', 'total_logged_hours',
            'active_members', 'progress_percentage', 'metrics_3d',
            'created_at',
        ]
        read_only_fields = ['id', 'created_at']