"""
Serializers for Agile app.
"""
from rest_framework import serializers
from django.db.models import Count, Sum, Q
from django.utils import timezone

from agile.models import (
    Sprint, Board, Column, Card, Swimlane, Backlog, BacklogItem,
    Epic, Roadmap, RoadmapItem, VelocityRecord, BurndownDataPoint, CumulativeFlowDataPoint
)
from projects.serializers import TaskSimpleSerializer
from accounts.serializers import UserSimpleSerializer


class SprintSimpleSerializer(serializers.ModelSerializer):
    """Simple sprint serializer."""
    task_count = serializers.IntegerField(read_only=True)
    completed_task_count = serializers.IntegerField(read_only=True)
    progress = serializers.FloatField(read_only=True)
    is_active = serializers.BooleanField(read_only=True)
    days_remaining = serializers.IntegerField(read_only=True)

    class Meta:
        model = Sprint
        fields = [
            'id', 'name', 'goal', 'start_date', 'end_date',
            'status', 'capacity_hours', 'velocity_points',
            'task_count', 'completed_task_count', 'progress',
            'is_active', 'is_overdue', 'days_remaining',
            'created', 'modified',
        ]


class SprintSerializer(serializers.ModelSerializer):
    """Full sprint serializer."""
    created_by = UserSimpleSerializer(read_only=True)
    updated_by = UserSimpleSerializer(read_only=True)
    completed_by = UserSimpleSerializer(read_only=True)
    project = serializers.SerializerMethodField()
    task_count = serializers.IntegerField(read_only=True)
    completed_task_count = serializers.IntegerField(read_only=True)
    progress = serializers.FloatField(read_only=True)
    is_active = serializers.BooleanField(read_only=True)
    is_overdue = serializers.BooleanField(read_only=True)
    days_remaining = serializers.IntegerField(read_only=True)
    tasks = serializers.SerializerMethodField()
    velocity_record = serializers.SerializerMethodField()
    burndown_data = serializers.SerializerMethodField()

    class Meta:
        model = Sprint
        fields = '__all__'
        read_only_fields = ['id', 'project', 'created', 'modified', 'completed_at', 'completed_by']

    def get_project(self, obj):
        return {'id': str(obj.project.id), 'key': obj.project.key, 'name': obj.project.name}

    def get_tasks(self, obj):
        tasks = obj.tasks.filter(is_active=True).order_by('status', '-priority', 'number')
        return TaskSimpleSerializer(tasks, many=True, context=self.context).data

    def get_velocity_record(self, obj):
        if hasattr(obj, 'velocity_record'):
            return VelocityRecordSerializer(obj.velocity_record).data
        return None

    def get_burndown_data(self, obj):
        data = obj.burndown_data.all()
        return BurndownDataPointSerializer(data, many=True).data


class SprintCreateSerializer(serializers.ModelSerializer):
    """Serializer for creating sprint."""
    class Meta:
        model = Sprint
        fields = ['name', 'goal', 'start_date', 'end_date', 'capacity_hours']

    def validate(self, attrs):
        if attrs['start_date'] >= attrs['end_date']:
            raise serializers.ValidationError('End date must be after start date')

        # Check for overlapping sprints
        project = self.context['project']
        overlapping = Sprint.objects.filter(
            project=project,
            status__in=[Sprint.Status.PLANNED, Sprint.Status.ACTIVE],
        ).filter(
            Q(start_date__lte=attrs['end_date']) & Q(end_date__gte=attrs['start_date'])
        )
        if self.instance:
            overlapping = overlapping.exclude(pk=self.instance.pk)
        if overlapping.exists():
            raise serializers.ValidationError('Sprint dates overlap with another sprint')

        return attrs

    def create(self, validated_data):
        project = self.context['project']
        validated_data['project'] = project
        return super().create(validated_data)


class ColumnSerializer(serializers.ModelSerializer):
    """Column serializer."""
    cards = serializers.SerializerMethodField()
    card_count = serializers.IntegerField(read_only=True)
    is_wip_exceeded = serializers.BooleanField(read_only=True)

    class Meta:
        model = Column
        fields = '__all__'
        read_only_fields = ['id', 'board', 'created', 'modified']

    def get_cards(self, obj):
        cards = obj.cards.filter(is_active=True).select_related('task').order_by('position')
        return CardSerializer(cards, many=True, context=self.context).data


class ColumnSimpleSerializer(serializers.ModelSerializer):
    """Simple column serializer."""
    card_count = serializers.IntegerField(read_only=True)
    is_wip_exceeded = serializers.BooleanField(read_only=True)

    class Meta:
        model = Column
        fields = ['id', 'name', 'description', 'statuses', 'wip_limit', 'wip_limit_enabled', 'color', 'is_done_column', 'order', 'card_count', 'is_wip_exceeded']


class CardSerializer(serializers.ModelSerializer):
    """Card serializer."""
    task = TaskSimpleSerializer(read_only=True)

    class Meta:
        model = Card
        fields = '__all__'
        read_only_fields = ['id', 'board', 'created', 'modified', 'created_by', 'updated_by']


class CardMoveSerializer(serializers.Serializer):
    """Serializer for moving cards."""
    card_id = serializers.UUIDField()
    from_column_id = serializers.UUIDField()
    to_column_id = serializers.UUIDField()
    position = serializers.IntegerField()


class SwimlaneSerializer(serializers.ModelSerializer):
    """Swimlane serializer."""
    class Meta:
        model = Swimlane
        fields = '__all__'
        read_only_fields = ['id', 'board', 'created', 'modified']


class BoardSerializer(serializers.ModelSerializer):
    """Board serializer."""
    columns = ColumnSimpleSerializer(many=True, read_only=True)
    swimlanes = SwimlaneSerializer(many=True, read_only=True)
    project = serializers.SerializerMethodField()
    created_by = UserSimpleSerializer(read_only=True)

    class Meta:
        model = Board
        fields = '__all__'
        read_only_fields = ['id', 'project', 'created', 'modified', 'created_by', 'updated_by']

    def get_project(self, obj):
        return {'id': str(obj.project.id), 'key': obj.project.key, 'name': obj.project.name}


class BoardDetailSerializer(BoardSerializer):
    """Detailed board serializer with full columns and cards."""
    columns = ColumnSerializer(many=True, read_only=True)


class BoardCreateSerializer(serializers.ModelSerializer):
    """Serializer for creating board."""
    class Meta:
        model = Board
        fields = ['name', 'description', 'board_type', 'filter_query', 'quick_filters', 'show_estimates', 'show_assignee', 'show_priority', 'show_labels', 'card_cover_images']

    def create(self, validated_data):
        project = self.context['project']
        validated_data['project'] = project
        return super().create(validated_data)


class BacklogItemSerializer(serializers.ModelSerializer):
    """Backlog item serializer."""
    task = TaskSimpleSerializer(read_only=True)

    class Meta:
        model = BacklogItem
        fields = '__all__'
        read_only_fields = ['id', 'backlog', 'created', 'modified']


class BacklogSerializer(serializers.ModelSerializer):
    """Backlog serializer."""
    items = BacklogItemSerializer(many=True, read_only=True)
    project = serializers.SerializerMethodField()

    class Meta:
        model = Backlog
        fields = '__all__'
        read_only_fields = ['id', 'project', 'created', 'modified']

    def get_project(self, obj):
        return {'id': str(obj.project.id), 'key': obj.project.key, 'name': obj.project.name}


class EpicSerializer(serializers.ModelSerializer):
    """Epic serializer."""
    project = serializers.SerializerMethodField()
    owner = UserSimpleSerializer(read_only=True)
    owner_id = serializers.UUIDField(write_only=True, required=False, allow_null=True)
    created_by = UserSimpleSerializer(read_only=True)
    task_count = serializers.IntegerField(read_only=True)
    completed_task_count = serializers.IntegerField(read_only=True)
    progress = serializers.FloatField(read_only=True)
    roadmap_items = serializers.SerializerMethodField()

    class Meta:
        model = Epic
        fields = '__all__'
        read_only_fields = ['id', 'project', 'progress', 'created', 'modified', 'created_by', 'updated_by']

    def get_project(self, obj):
        return {'id': str(obj.project.id), 'key': obj.project.key, 'name': obj.project.name}

    def get_roadmap_items(self, obj):
        items = obj.roadmap_items.select_related('roadmap')
        return RoadmapItemSimpleSerializer(items, many=True, context=self.context).data


class EpicSimpleSerializer(serializers.ModelSerializer):
    """Simple epic serializer."""
    task_count = serializers.IntegerField(read_only=True)
    progress = serializers.FloatField(read_only=True)

    class Meta:
        model = Epic
        fields = ['id', 'name', 'description', 'color', 'status', 'priority', 'progress', 'target_start', 'target_end', 'owner', 'task_count']


class RoadmapItemSerializer(serializers.ModelSerializer):
    """Roadmap item serializer."""
    epic = EpicSimpleSerializer(read_only=True)
    epic_id = serializers.UUIDField(write_only=True)

    class Meta:
        model = RoadmapItem
        fields = '__all__'
        read_only_fields = ['id', 'roadmap', 'created', 'modified']


class RoadmapItemSimpleSerializer(serializers.ModelSerializer):
    """Simple roadmap item serializer."""
    epic = EpicSimpleSerializer(read_only=True)

    class Meta:
        model = RoadmapItem
        fields = ['id', 'epic', 'start_date', 'end_date', 'progress']


class RoadmapSerializer(serializers.ModelSerializer):
    """Roadmap serializer."""
    items = RoadmapItemSimpleSerializer(many=True, read_only=True)
    project = serializers.SerializerMethodField()
    created_by = UserSimpleSerializer(read_only=True)

    class Meta:
        model = Roadmap
        fields = '__all__'
        read_only_fields = ['id', 'project', 'created', 'modified']

    def get_project(self, obj):
        return {'id': str(obj.project.id), 'key': obj.project.key, 'name': obj.project.name}


class VelocityRecordSerializer(serializers.ModelSerializer):
    """Velocity record serializer."""
    sprint = SprintSimpleSerializer(read_only=True)

    class Meta:
        model = VelocityRecord
        fields = '__all__'
        read_only_fields = '__all__'


class BurndownDataPointSerializer(serializers.ModelSerializer):
    """Burndown data point serializer."""
    class Meta:
        model = BurndownDataPoint
        fields = '__all__'
        read_only_fields = '__all__'


class CumulativeFlowDataPointSerializer(serializers.ModelSerializer):
    """Cumulative flow data point serializer."""
    class Meta:
        model = CumulativeFlowDataPoint
        fields = '__all__'
        read_only_fields = '__all__'


# Sprint reports
class SprintReportSerializer(serializers.Serializer):
    """Sprint report serializer."""
    sprint = SprintSimpleSerializer()
    velocity = VelocityRecordSerializer()
    burndown = BurndownDataPointSerializer(many=True)
    completed_tasks = TaskSimpleSerializer(many=True)
    incomplete_tasks = TaskSimpleSerializer(many=True)
    scope_changes = serializers.DictField()
    team_performance = serializers.DictField()


class VelocityChartSerializer(serializers.Serializer):
    """Velocity chart data."""
    sprints = SprintSimpleSerializer(many=True)
    average_velocity = serializers.DecimalField(max_digits=6, decimal_places=1)
    trend = serializers.ListField(child=serializers.DecimalField(max_digits=6, decimal_places=1))