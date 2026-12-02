"""
Serializers for Resources app.
"""
from rest_framework import serializers
from django.db.models import Sum, Count
from django.utils import timezone

from resources.models import (
    Resource, Capacity, Allocation, Timesheet, TimesheetEntry,
    Holiday, WorkLog, ResourceRequest
)
from accounts.serializers import UserSimpleSerializer
from projects.serializers import ProjectSimpleSerializer, TaskSimpleSerializer


class ResourceSerializer(serializers.ModelSerializer):
    """Resource serializer."""
    user = UserSimpleSerializer(read_only=True)
    user_id = serializers.UUIDField(write_only=True, required=False, allow_null=True)
    manager = serializers.SerializerMethodField()
    allocation_count = serializers.IntegerField(read_only=True)
    current_allocations = serializers.SerializerMethodField()
    is_available = serializers.BooleanField(read_only=True)

    class Meta:
        model = Resource
        fields = '__all__'
        read_only_fields = ['id', 'organization', 'created', 'modified', 'created_by', 'updated_by']

    def get_manager(self, obj):
        if obj.manager:
            return {'id': str(obj.manager.id), 'name': obj.manager.name}
        return None

    def get_current_allocations(self, obj):
        today = timezone.now().date()
        allocations = obj.allocations.filter(
            status=Allocation.Status.ACTIVE,
            start_date__lte=today,
            end_date__gte=today
        ).select_related('project')
        return AllocationSimpleSerializer(allocations, many=True, context=self.context).data


class ResourceSimpleSerializer(serializers.ModelSerializer):
    """Simple resource serializer."""
    user = UserSimpleSerializer(read_only=True)
    class Meta:
        model = Resource
        fields = ['id', 'name', 'resource_type', 'role', 'email', 'user', 'is_active']


class CapacitySerializer(serializers.ModelSerializer):
    """Capacity serializer."""
    resource = ResourceSimpleSerializer(read_only=True)
    resource_id = serializers.UUIDField(write_only=True)

    class Meta:
        model = Capacity
        fields = '__all__'
        read_only_fields = ['id', 'organization', 'created', 'modified']


class AllocationSerializer(serializers.ModelSerializer):
    """Allocation serializer."""
    resource = ResourceSimpleSerializer(read_only=True)
    resource_id = serializers.UUIDField(write_only=True)
    project = ProjectSimpleSerializer(read_only=True)
    requested_by = UserSimpleSerializer(read_only=True)
    approved_by = UserSimpleSerializer(read_only=True)
    is_active_now = serializers.BooleanField(read_only=True)

    class Meta:
        model = Allocation
        fields = '__all__'
        read_only_fields = ['id', 'project', 'requested_by', 'approved_by', 'approved_at', 'created', 'modified', 'created_by', 'updated_by']


class AllocationSimpleSerializer(serializers.ModelSerializer):
    """Simple allocation serializer."""
    project = ProjectSimpleSerializer(read_only=True)
    class Meta:
        model = Allocation
        fields = ['id', 'project', 'allocation_percentage', 'hours_per_week', 'start_date', 'end_date', 'status', 'role']


class AllocationCreateSerializer(serializers.ModelSerializer):
    """Serializer for creating allocation request."""
    class Meta:
        model = Allocation
        fields = ['resource_id', 'allocation_percentage', 'hours_per_week', 'start_date', 'end_date', 'role', 'notes']

    def create(self, validated_data):
        request = self.context['request']
        project = self.context['project']

        validated_data['project'] = project
        validated_data['requested_by'] = request.user
        validated_data['status'] = Allocation.Status.REQUESTED

        return super().create(validated_data)


class TimesheetEntrySerializer(serializers.ModelSerializer):
    """Timesheet entry serializer."""
    task = TaskSimpleSerializer(read_only=True)
    task_id = serializers.UUIDField(write_only=True, required=False, allow_null=True)
    allocation = AllocationSimpleSerializer(read_only=True)
    allocation_id = serializers.UUIDField(write_only=True, required=False, allow_null=True)
    cost_amount = serializers.DecimalField(max_digits=10, decimal_places=2, read_only=True)
    bill_amount = serializers.DecimalField(max_digits=10, decimal_places=2, read_only=True)

    class Meta:
        model = TimesheetEntry
        fields = '__all__'
        read_only_fields = ['id', 'timesheet', 'cost_amount', 'bill_amount', 'created', 'modified']


class TimesheetSerializer(serializers.ModelSerializer):
    """Timesheet serializer."""
    resource = ResourceSimpleSerializer(read_only=True)
    resource_id = serializers.UUIDField(write_only_required=False, allow_null=True)
    project = ProjectSimpleSerializer(read_only=True)
    submitted_by = UserSimpleSerializer(read_only=True)
    approved_by = UserSimpleSerializer(read_only=True)
    rejected_by = UserSimpleSerializer(read_only=True)
    entries = TimesheetEntrySerializer(many=True, read_only=True)

    class Meta:
        model = Timesheet
        fields = '__all__'
        read_only_fields = ['id', 'project', 'total_hours', 'billable_hours', 'submitted_at', 'submitted_by', 'approved_at', 'approved_by', 'rejected_at', 'rejected_by', 'rejection_reason', 'created', 'modified']


class TimesheetCreateSerializer(serializers.ModelSerializer):
    """Serializer for creating timesheet."""
    entries = TimesheetEntrySerializer(many=True, required=False)

    class Meta:
        model = Timesheet
        fields = ['resource_id', 'period_start', 'period_end', 'entries']

    def create(self, validated_data):
        entries_data = validated_data.pop('entries', [])
        request = self.context['request']
        project = self.context['project']

        validated_data['project'] = project
        validated_data['resource_id'] = validated_data.get('resource_id') or request.user.resource.id if hasattr(request.user, 'resource') else None

        timesheet = Timesheet.objects.create(**validated_data)

        for entry_data in entries_data:
            TimesheetEntry.objects.create(timesheet=timesheet, **entry_data)

        timesheet.calculate_totals()
        return timesheet


class TimesheetSubmitSerializer(serializers.Serializer):
    """Serializer for submitting timesheet."""
    pass


class TimesheetApprovalSerializer(serializers.Serializer):
    """Serializer for approving/rejecting timesheet."""
    action = serializers.ChoiceField(choices=['approve', 'reject'])
    rejection_reason = serializers.CharField(required=False, allow_blank=True)


class HolidaySerializer(serializers.ModelSerializer):
    """Holiday serializer."""
    resources = ResourceSimpleSerializer(many=True, read_only=True)
    resource_ids = serializers.ListField(child=serializers.UUIDField(), write_only=True, required=False)
    teams = serializers.SerializerMethodField()
    team_ids = serializers.ListField(child=serializers.UUIDField(), write_only=True, required=False)

    class Meta:
        model = Holiday
        fields = '__all__'
        read_only_fields = ['id', 'organization', 'created', 'modified']

    def get_teams(self, obj):
        return [{'id': str(t.id), 'name': t.name} for t in obj.teams.all()]


class WorkLogSerializer(serializers.ModelSerializer):
    """Work log serializer."""
    user = UserSimpleSerializer(read_only=True)
    task = TaskSimpleSerializer(read_only=True)
    task_id = serializers.UUIDField(write_only=True)

    class Meta:
        model = WorkLog
        fields = '__all__'
        read_only_fields = ['id', 'project', 'user', 'duration', 'hours', 'created', 'modified']

    def create(self, validated_data):
        request = self.context['request']
        project = self.context['project']

        validated_data['project'] = project
        validated_data['user'] = request.user

        return super().create(validated_data)


class WorkLogTimerSerializer(serializers.Serializer):
    """Serializer for timer operations."""
    task_id = serializers.UUIDField()
    description = serializers.CharField(required=False, allow_blank=True)


class ResourceRequestSerializer(serializers.ModelSerializer):
    """Resource request serializer."""
    project = ProjectSimpleSerializer(read_only=True)
    requested_by = UserSimpleSerializer(read_only=True)
    approved_by = UserSimpleSerializer(read_only=True)
    fulfilled_by = ResourceSimpleSerializer(read_only=True)

    class Meta:
        model = ResourceRequest
        fields = '__all__'
        read_only_fields = ['id', 'project', 'requested_by', 'approved_by', 'approved_at', 'fulfilled_by', 'created', 'modified']


class ResourceRequestCreateSerializer(serializers.ModelSerializer):
    """Serializer for creating resource request."""
    class Meta:
        model = ResourceRequest
        fields = ['resource_type', 'role', 'skills_required', 'quantity', 'hours_per_week', 'start_date', 'end_date']

    def create(self, validated_data):
        request = self.context['request']
        project = self.context['project']

        validated_data['project'] = project
        validated_data['requested_by'] = request.user
        validated_data['status'] = ResourceRequest.Status.SUBMITTED

        return super().create(validated_data)


# Utilization report serializers
class UtilizationSummarySerializer(serializers.Serializer):
    """Resource utilization summary."""
    resource = ResourceSimpleSerializer()
    period_start = serializers.DateField()
    period_end = serializers.DateField()
    total_capacity_hours = serializers.DecimalField(max_digits=8, decimal_places=1)
    allocated_hours = serializers.DecimalField(max_digits=8, decimal_places=1)
    logged_hours = serializers.DecimalField(max_digits=8, decimal_places=1)
    utilization_percentage = serializers.DecimalField(max_digits=5, decimal_places=1)
    overallocation = serializers.BooleanField()
    allocations = AllocationSimpleSerializer(many=True)


class TeamUtilizationSerializer(serializers.Serializer):
    """Team utilization serializer."""
    team = serializers.DictField()
    period_start = serializers.DateField()
    period_end = serializers.DateField()
    members = UtilizationSummarySerializer(many=True)
    team_capacity = serializers.DecimalField(max_digits=8, decimal_places=1)
    team_allocated = serializers.DecimalField(max_digits=8, decimal_places=1)
    team_utilization = serializers.DecimalField(max_digits=5, decimal_places=1)