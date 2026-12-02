"""
Serializers for Dashboards app.
"""
from rest_framework import serializers
from django.db.models import Count
from django.utils import timezone

from dashboards.models import (
    Dashboard, Widget, Report, ReportExecution, Chart,
    DashboardTemplate, SavedFilter
)
from accounts.serializers import UserSimpleSerializer
from projects.serializers import ProjectSimpleSerializer


class WidgetSerializer(serializers.ModelSerializer):
    """Widget serializer."""
    created_by = UserSimpleSerializer(read_only=True)

    class Meta:
        model = Widget
        fields = '__all__'
        read_only_fields = ['id', 'dashboard', 'cached_data', 'cached_at', 'created', 'modified', 'created_by', 'updated_by']


class WidgetSimpleSerializer(serializers.ModelSerializer):
    """Simple widget serializer."""
    class Meta:
        model = Widget
        fields = ['id', 'widget_type', 'title', 'x', 'y', 'width', 'height', 'auto_refresh', 'refresh_interval']


class DashboardSerializer(serializers.ModelSerializer):
    """Dashboard serializer."""
    widgets = WidgetSimpleSerializer(many=True, read_only=True)
    owner = UserSimpleSerializer(read_only=True)
    project = ProjectSimpleSerializer(read_only=True)
    shared_with = UserSimpleSerializer(many=True, read_only=True)
    widget_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = Dashboard
        fields = '__all__'
        read_only_fields = ['id', 'owner', 'project', 'created', 'modified', 'created_by', 'updated_by']


class DashboardDetailSerializer(DashboardSerializer):
    """Detailed dashboard serializer with full widgets."""
    widgets = WidgetSerializer(many=True, read_only=True)


class DashboardCreateSerializer(serializers.ModelSerializer):
    """Serializer for creating dashboard."""
    class Meta:
        model = Dashboard
        fields = ['name', 'description', 'dashboard_type', 'layout', 'columns', 'row_height', 'is_public', 'is_default']

    def create(self, validated_data):
        request = self.context['request']
        project = self.context.get('project')

        validated_data['owner'] = request.user
        if project:
            validated_data['project'] = project

        # Set default layout if not provided
        if not validated_data.get('layout'):
            validated_data['layout'] = {'breakpoints': {'lg': 1200, 'md': 996, 'sm': 768, 'xs': 480}, 'cols': 12}

        return super().create(validated_data)

    def validate(self, attrs):
        # Check if user can create default dashboard
        if attrs.get('is_default'):
            request = self.context['request']
            project = self.context.get('project')
            if project:
                existing = Dashboard.objects.filter(project=project, is_default=True, is_active=True).exists()
                if existing:
                    raise serializers.ValidationError('A default dashboard already exists for this project')
            else:
                existing = Dashboard.objects.filter(owner=request.user, project__isnull=True, is_default=True, is_active=True).exists()
                if existing:
                    raise serializers.ValidationError('You already have a default personal dashboard')
        return attrs


class ReportSerializer(serializers.ModelSerializer):
    """Report serializer."""
    owner = UserSimpleSerializer(read_only=True)
    organization = serializers.SerializerMethodField()
    project = ProjectSimpleSerializer(read_only=True)
    execution_count = serializers.IntegerField(read_only=True)
    last_execution = serializers.SerializerMethodField()

    class Meta:
        model = Report
        fields = '__all__'
        read_only_fields = ['id', 'owner', 'organization', 'project', 'last_generated', 'next_generation', 'created', 'modified', 'created_by', 'updated_by']

    def get_organization(self, obj):
        return {'id': str(obj.organization.id), 'name': obj.organization.name, 'slug': obj.organization.slug}

    def get_last_execution(self, obj):
        execution = obj.executions.order_by('-created').first()
        if execution:
            return ReportExecutionSimpleSerializer(execution).data
        return None


class ReportSimpleSerializer(serializers.ModelSerializer):
    """Simple report serializer."""
    class Meta:
        model = Report
        fields = ['id', 'name', 'description', 'report_type', 'is_scheduled', 'schedule_cron', 'default_format']


class ReportCreateSerializer(serializers.ModelSerializer):
    """Serializer for creating report."""
    class Meta:
        model = Report
        fields = ['name', 'description', 'report_type', 'template', 'query_config', 'parameters', 'is_scheduled', 'schedule_cron', 'schedule_timezone', 'email_recipients', 'email_subject', 'email_body', 'default_format']

    def create(self, validated_data):
        request = self.context['request']
        project = self.context.get('project')
        organization = request.organization

        validated_data['owner'] = request.user
        validated_data['organization'] = organization
        if project:
            validated_data['project'] = project

        # Calculate next generation if scheduled
        if validated_data.get('is_scheduled') and validated_data.get('schedule_cron'):
            from croniter import croniter
            base = timezone.now()
            cron = croniter(validated_data['schedule_cron'], base)
            validated_data['next_generation'] = cron.get_next(timezone.datetime)

        return super().create(validated_data)


class ReportExecutionSerializer(serializers.ModelSerializer):
    """Report execution serializer."""
    report = ReportSimpleSerializer(read_only=True)
    triggered_by = UserSimpleSerializer(read_only=True)
    download_url = serializers.SerializerMethodField()

    class Meta:
        model = ReportExecution
        fields = '__all__'
        read_only_fields = '__all__'

    def get_download_url(self, obj):
        if obj.output_file:
            request = self.context.get('request')
            if request:
                return request.build_absolute_uri(obj.output_file.url)
        return None


class ReportExecutionSimpleSerializer(serializers.ModelSerializer):
    """Simple report execution serializer."""
    class Meta:
        model = ReportExecution
        fields = ['id', 'status', 'format', 'started_at', 'completed_at', 'duration', 'error_message']


class ChartSerializer(serializers.ModelSerializer):
    """Chart serializer."""
    owner = UserSimpleSerializer(read_only=True)
    organization = serializers.SerializerMethodField()
    project = ProjectSimpleSerializer(read_only=True)

    class Meta:
        model = Chart
        fields = '__all__'
        read_only_fields = ['id', 'owner', 'organization', 'project', 'created', 'modified', 'created_by', 'updated_by']

    def get_organization(self, obj):
        return {'id': str(obj.organization.id), 'name': obj.organization.name, 'slug': obj.organization.slug}


class DashboardTemplateSerializer(serializers.ModelSerializer):
    """Dashboard template serializer."""
    owner = UserSimpleSerializer(read_only=True)
    organization = serializers.SerializerMethodField()

    class Meta:
        model = DashboardTemplate
        fields = '__all__'
        read_only_fields = ['id', 'owner', 'organization', 'created', 'modified']

    def get_organization(self, obj):
        return {'id': str(obj.organization.id), 'name': obj.organization.name, 'slug': obj.organization.slug}


class DashboardTemplateListSerializer(serializers.ModelSerializer):
    """List serializer for dashboard templates."""
    class Meta:
        model = DashboardTemplate
        fields = ['id', 'name', 'description', 'category', 'thumbnail', 'is_system', 'is_active']


class SavedFilterSerializer(serializers.ModelSerializer):
    """Saved filter serializer."""
    owner = UserSimpleSerializer(read_only=True)
    project = ProjectSimpleSerializer(read_only=True)

    class Meta:
        model = SavedFilter
        fields = '__all__'
        read_only_fields = ['id', 'owner', 'organization', 'project', 'created', 'modified']

    def validate_filter_config(self, value):
        # Basic validation of filter config structure
        if not isinstance(value, dict):
            raise serializers.ValidationError('Filter config must be a JSON object')
        return value