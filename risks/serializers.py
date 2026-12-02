"""
Serializers for Risks app.
"""
from rest_framework import serializers
from django.db.models import Count
from django.utils import timezone

from risks.models import (
    RiskCategory, Risk, RiskMitigation, Issue, RAIDLog,
    RiskAssessment, RiskRegister
)
from accounts.serializers import UserSimpleSerializer
from projects.serializers import ProjectSimpleSerializer, TaskSimpleSerializer


class RiskCategorySerializer(serializers.ModelSerializer):
    """Risk category serializer."""
    risk_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = RiskCategory
        fields = '__all__'
        read_only_fields = ['id', 'organization', 'created', 'modified']


class RiskMitigationSerializer(serializers.ModelSerializer):
    """Risk mitigation serializer."""
    owner = UserSimpleSerializer(read_only=True)
    owner_id = serializers.UUIDField(write_only=True, required=False, allow_null=True)
    related_task = TaskSimpleSerializer(read_only=True)
    related_task_id = serializers.UUIDField(write_only=True, required=False, allow_null=True)

    class Meta:
        model = RiskMitigation
        fields = '__all__'
        read_only_fields = ['id', 'risk', 'project', 'created', 'modified']


class RiskSerializer(serializers.ModelSerializer):
    """Risk serializer."""
    project = ProjectSimpleSerializer(read_only=True)
    category = RiskCategorySerializer(read_only=True)
    category_id = serializers.UUIDField(write_only=True, required=False, allow_null=True)
    owner = UserSimpleSerializer(read_only=True)
    owner_id = serializers.UUIDField(write_only=True, required=False, allow_null=True)
    mitigations = RiskMitigationSerializer(many=True, read_only=True)
    related_tasks = TaskSimpleSerializer(many=True, read_only=True)
    related_task_ids = serializers.ListField(child=serializers.UUIDField(), write_only=True, required=False)
    risk_level = serializers.CharField(read_only=True)
    is_overdue = serializers.BooleanField(read_only=True)

    class Meta:
        model = Risk
        fields = '__all__'
        read_only_fields = ['id', 'project', 'risk_score', 'actual_resolution_date', 'created', 'modified', 'created_by', 'updated_by']

    def create(self, validated_data):
        related_task_ids = validated_data.pop('related_task_ids', [])
        request = self.context['request']
        project = self.context['project']

        validated_data['project'] = project

        risk = Risk.objects.create(**validated_data)

        if related_task_ids:
            risk.related_tasks.set(related_task_ids)

        return risk

    def update(self, instance, validated_data):
        related_task_ids = validated_data.pop('related_task_ids', None)

        risk = super().update(instance, validated_data)

        if related_task_ids is not None:
            risk.related_tasks.set(related_task_ids)

        return risk


class RiskSimpleSerializer(serializers.ModelSerializer):
    """Simple risk serializer."""
    category = RiskCategorySerializer(read_only=True)
    owner = UserSimpleSerializer(read_only=True)
    risk_level = serializers.CharField(read_only=True)
    is_overdue = serializers.BooleanField(read_only=True)

    class Meta:
        model = Risk
        fields = ['id', 'title', 'category', 'impact', 'likelihood', 'risk_score', 'risk_level', 'status', 'priority', 'owner', 'target_resolution_date', 'is_overdue']


class IssueSerializer(serializers.ModelSerializer):
    """Issue serializer."""
    project = ProjectSimpleSerializer(read_only=True)
    assignee = UserSimpleSerializer(read_only=True)
    assignee_id = serializers.UUIDField(write_only=True, required=False, allow_null=True)
    reporter = UserSimpleSerializer(read_only=True)
    escalated_to = UserSimpleSerializer(read_only=True)
    escalated_to_id = serializers.UUIDField(write_only=True, required=False, allow_null=True)
    related_tasks = TaskSimpleSerializer(many=True, read_only=True)
    related_task_ids = serializers.ListField(child=serializers.UUIDField(), write_only=True, required=False)
    related_risks = RiskSimpleSerializer(many=True, read_only=True)
    related_risk_ids = serializers.ListField(child=serializers.UUIDField(), write_only=True, required=False)
    blocked_tasks = TaskSimpleSerializer(many=True, read_only=True)
    blocked_task_ids = serializers.ListField(child=serializers.UUIDField(), write_only=True, required=False)
    is_overdue = serializers.BooleanField(read_only=True)
    time_to_resolve = serializers.SerializerMethodField()

    class Meta:
        model = Issue
        fields = '__all__'
        read_only_fields = ['id', 'project', 'reporter', 'reported_date', 'resolved_date', 'closed_date', 'escalated', 'escalated_at', 'escalated_to', 'created', 'modified']

    def get_time_to_resolve(self, obj):
        if obj.time_to_resolve:
            return {
                'days': obj.time_to_resolve.days,
                'seconds': obj.time_to_resolve.seconds,
            }
        return None

    def create(self, validated_data):
        related_task_ids = validated_data.pop('related_task_ids', [])
        related_risk_ids = validated_data.pop('related_risk_ids', [])
        blocked_task_ids = validated_data.pop('blocked_task_ids', [])
        request = self.context['request']
        project = self.context['project']

        validated_data['project'] = project
        validated_data['reporter'] = request.user

        issue = Issue.objects.create(**validated_data)

        if related_task_ids:
            issue.related_tasks.set(related_task_ids)
        if related_risk_ids:
            issue.related_risks.set(related_risk_ids)
        if blocked_task_ids:
            issue.blocked_tasks.set(blocked_task_ids)

        return issue

    def update(self, instance, validated_data):
        related_task_ids = validated_data.pop('related_task_ids', None)
        related_risk_ids = validated_data.pop('related_risk_ids', None)
        blocked_task_ids = validated_data.pop('blocked_task_ids', None)

        issue = super().update(instance, validated_data)

        if related_task_ids is not None:
            issue.related_tasks.set(related_task_ids)
        if related_risk_ids is not None:
            issue.related_risks.set(related_risk_ids)
        if blocked_task_ids is not None:
            issue.blocked_tasks.set(blocked_task_ids)

        return issue


class IssueSimpleSerializer(serializers.ModelSerializer):
    """Simple issue serializer."""
    assignee = UserSimpleSerializer(read_only=True)
    reporter = UserSimpleSerializer(read_only=True)
    is_overdue = serializers.BooleanField(read_only=True)

    class Meta:
        model = Issue
        fields = ['id', 'title', 'issue_type', 'severity', 'status', 'priority', 'assignee', 'reporter', 'reported_date', 'target_resolution_date', 'is_overdue', 'escalated']


class RAIDLogSerializer(serializers.ModelSerializer):
    """RAID log serializer."""
    project = ProjectSimpleSerializer(read_only=True)
    owner = UserSimpleSerializer(read_only=True)
    owner_id = serializers.UUIDField(write_only=True, required=False, allow_null=True)
    related_risk = RiskSimpleSerializer(read_only=True)
    related_risk_id = serializers.UUIDField(write_only=True, required=False, allow_null=True)
    related_issue = IssueSimpleSerializer(read_only=True)
    related_issue_id = serializers.UUIDField(write_only=True, required=False, allow_null=True)
    related_task = TaskSimpleSerializer(read_only=True)
    related_task_id = serializers.UUIDField(write_only=True, required=False, allow_null=True)

    class Meta:
        model = RAIDLog
        fields = '__all__'
        read_only_fields = ['id', 'project', 'created', 'modified']


class RAIDLogSimpleSerializer(serializers.ModelSerializer):
    """Simple RAID log serializer."""
    owner = UserSimpleSerializer(read_only=True)

    class Meta:
        model = RAIDLog
        fields = ['id', 'entry_type', 'title', 'status', 'priority', 'owner', 'identified_date', 'target_date', 'risk_score', 'severity']


class RiskAssessmentSerializer(serializers.ModelSerializer):
    """Risk assessment serializer."""
    project = ProjectSimpleSerializer(read_only=True)
    facilitator = UserSimpleSerializer(read_only=True)
    participants = UserSimpleSerializer(many=True, read_only=True)
    participant_ids = serializers.ListField(child=serializers.UUIDField(), write_only=True, required=False)

    class Meta:
        model = RiskAssessment
        fields = '__all__'
        read_only_fields = ['id', 'project', 'total_risks', 'high_risks', 'medium_risks', 'low_risks', 'created', 'modified']


class RiskRegisterSerializer(serializers.ModelSerializer):
    """Risk register serializer."""
    project = ProjectSimpleSerializer(read_only=True)

    class Meta:
        model = RiskRegister
        fields = '__all__'
        read_only_fields = ['id', 'project', 'created', 'modified']


# Risk Matrix serializer
class RiskMatrixSerializer(serializers.Serializer):
    """Risk matrix (impact vs likelihood)."""
    matrix = serializers.DictField()
    total_risks = serializers.IntegerField()
    by_level = serializers.DictField()


# Risk Burndown serializer
class RiskBurndownSerializer(serializers.Serializer):
    """Risk burndown data."""
    date = serializers.DateField()
    open_risks = serializers.IntegerField()
    high_risks = serializers.IntegerField()
    medium_risks = serializers.IntegerField()
    low_risks = serializers.IntegerField()