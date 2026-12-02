"""
Serializers for Integrations app.
"""
from rest_framework import serializers
from django.db.models import Count
from django.utils import timezone

from integrations.models import (
    Integration, IntegrationSyncLog,
    GitRepository, GitCommit, GitPullRequest, GitBranch,
    JiraInstance, JiraProject, JiraIssue,
    SlackInstallation, SlackChannel,
    TeamsInstallation, TeamsChannel,
    CalendarIntegration, CalendarEvent,
    WebhookEndpoint, WebhookDelivery,
)
from accounts.serializers import UserSimpleSerializer
from projects.serializers import ProjectSimpleSerializer, TaskSimpleSerializer


class IntegrationSyncLogSerializer(serializers.ModelSerializer):
    """Integration sync log serializer."""
    class Meta:
        model = IntegrationSyncLog
        fields = '__all__'
        read_only_fields = '__all__'


class IntegrationSerializer(serializers.ModelSerializer):
    """Integration serializer."""
    project = ProjectSimpleSerializer(read_only=True)
    organization = serializers.SerializerMethodField()
    last_sync = IntegrationSyncLogSerializer(read_only=True)
    sync_stats = serializers.SerializerMethodField()

    class Meta:
        model = Integration
        fields = '__all__'
        read_only_fields = ['id', 'organization', 'project', 'access_token', 'refresh_token', 'token_expires_at', 'last_synced_at', 'last_sync_status', 'last_sync_error', 'created', 'modified']

    def get_organization(self, obj):
        return {'id': str(obj.organization.id), 'name': obj.organization.name, 'slug': obj.organization.slug}

    def get_sync_stats(self, obj):
        logs = obj.sync_logs.all()[:10]
        return {
            'total_syncs': obj.sync_logs.count(),
            'successful_syncs': obj.sync_logs.filter(status=IntegrationSyncLog.Status.COMPLETED).count(),
            'failed_syncs': obj.sync_logs.filter(status=IntegrationSyncLog.Status.FAILED).count(),
            'last_sync': IntegrationSyncLogSerializer(obj.sync_logs.first()).data if obj.sync_logs.exists() else None,
        }


class IntegrationCreateSerializer(serializers.ModelSerializer):
    """Serializer for creating integration."""
    class Meta:
        model = Integration
        fields = ['name', 'integration_type', 'config', 'credentials', 'auto_sync', 'sync_interval', 'field_mappings', 'sync_filters', 'webhook_url', 'webhook_secret']

    def create(self, validated_data):
        request = self.context['request']
        organization = request.organization
        project = self.context.get('project')

        validated_data['organization'] = organization
        if project:
            validated_data['project'] = project

        return super().create(validated_data)


class IntegrationTestSerializer(serializers.Serializer):
    """Serializer for testing integration connection."""
    pass


class GitRepositorySerializer(serializers.ModelSerializer):
    """Git repository serializer."""
    integration = serializers.SerializerMethodField()
    project = ProjectSimpleSerializer(read_only=True)
    commit_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = GitRepository
        fields = '__all__'
        read_only_fields = ['id', 'integration', 'project', 'last_synced_at', 'created', 'modified']

    def get_integration(self, obj):
        return {'id': str(obj.integration.id), 'name': obj.integration.name, 'type': obj.integration.integration_type}


class GitCommitSerializer(serializers.ModelSerializer):
    """Git commit serializer."""
    repository = serializers.SerializerMethodField()
    project = ProjectSimpleSerializer(read_only=True)
    tasks = TaskSimpleSerializer(many=True, read_only=True)
    task_ids = serializers.ListField(child=serializers.UUIDField(), write_only=True, required=False)

    class Meta:
        model = GitCommit
        fields = '__all__'
        read_only_fields = ['id', 'repository', 'project', 'created', 'modified']

    def get_repository(self, obj):
        return {'id': str(obj.repository.id), 'name': obj.repository.name, 'full_name': obj.repository.full_name}


class GitPullRequestSerializer(serializers.ModelSerializer):
    """Git pull request serializer."""
    repository = serializers.SerializerMethodField()
    project = ProjectSimpleSerializer(read_only=True)
    tasks = TaskSimpleSerializer(many=True, read_only=True)
    task_ids = serializers.ListField(child=serializers.UUIDField(), write_only=True, required=False)

    class Meta:
        model = GitPullRequest
        fields = '__all__'
        read_only_fields = ['id', 'repository', 'project', 'created', 'modified']

    def get_repository(self, obj):
        return {'id': str(obj.repository.id), 'name': obj.repository.name, 'full_name': obj.repository.full_name}


class GitBranchSerializer(serializers.ModelSerializer):
    """Git branch serializer."""
    repository = serializers.SerializerMethodField()

    class Meta:
        model = GitBranch
        fields = '__all__'
        read_only_fields = ['id', 'repository', 'created', 'modified']

    def get_repository(self, obj):
        return {'id': str(obj.repository.id), 'name': obj.repository.name}


class JiraInstanceSerializer(serializers.ModelSerializer):
    """Jira instance serializer."""
    project_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = JiraInstance
        fields = '__all__'
        read_only_fields = ['id', 'organization', 'created', 'modified']

    def to_representation(self, instance):
        data = super().to_representation(instance)
        # Don't expose credentials
        data.pop('password', None)
        data.pop('api_token', None)
        data.pop('private_key', None)
        return data


class JiraProjectSerializer(serializers.ModelSerializer):
    """Jira project serializer."""
    integration = serializers.SerializerMethodField()
    jira_instance = serializers.SerializerMethodField()
    project = ProjectSimpleSerializer(read_only=True)
    issue_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = JiraProject
        fields = '__all__'
        read_only_fields = ['id', 'integration', 'jira_instance', 'project', 'last_synced_at', 'created', 'modified']

    def get_integration(self, obj):
        return {'id': str(obj.integration.id), 'name': obj.integration.name}

    def get_jira_instance(self, obj):
        return {'id': str(obj.jira_instance.id), 'name': obj.jira_instance.name, 'url': obj.jira_instance.url}


class JiraIssueSerializer(serializers.ModelSerializer):
    """Jira issue serializer."""
    jira_project = serializers.SerializerMethodField()
    project = ProjectSimpleSerializer(read_only=True)
    tasks = TaskSimpleSerializer(many=True, read_only=True)
    task_ids = serializers.ListField(child=serializers.UUIDField(), write_only=True, required=False)

    class Meta:
        model = JiraIssue
        fields = '__all__'
        read_only_fields = ['id', 'jira_project', 'project', 'created', 'modified']

    def get_jira_project(self, obj):
        return {'id': str(obj.jira_project.id), 'key': obj.jira_project.key, 'name': obj.jira_project.name}


class SlackInstallationSerializer(serializers.ModelSerializer):
    """Slack installation serializer."""
    channel_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = SlackInstallation
        fields = '__all__'
        read_only_fields = ['id', 'organization', 'bot_token', 'user_token', 'created', 'modified']

    def to_representation(self, instance):
        data = super().to_representation(instance)
        data.pop('bot_token', None)
        data.pop('user_token', None)
        return data


class SlackChannelSerializer(serializers.ModelSerializer):
    """Slack channel serializer."""
    installation = serializers.SerializerMethodField()
    project = ProjectSimpleSerializer(read_only=True)

    class Meta:
        model = SlackChannel
        fields = '__all__'
        read_only_fields = ['id', 'installation', 'project', 'created', 'modified']

    def get_installation(self, obj):
        return {'id': str(obj.installation.id), 'team_name': obj.installation.team_name, 'team_id': obj.installation.team_id}


class TeamsInstallationSerializer(serializers.ModelSerializer):
    """Teams installation serializer."""
    channel_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = TeamsInstallation
        fields = '__all__'
        read_only_fields = ['id', 'organization', 'client_secret', 'access_token', 'refresh_token', 'token_expires_at', 'created', 'modified']

    def to_representation(self, instance):
        data = super().to_representation(instance)
        data.pop('client_secret', None)
        data.pop('access_token', None)
        data.pop('refresh_token', None)
        return data


class TeamsChannelSerializer(serializers.ModelSerializer):
    """Teams channel serializer."""
    installation = serializers.SerializerMethodField()
    project = ProjectSimpleSerializer(read_only=True)

    class Meta:
        model = TeamsChannel
        fields = '__all__'
        read_only_fields = ['id', 'installation', 'project', 'created', 'modified']

    def get_installation(self, obj):
        return {'id': str(obj.installation.id), 'tenant_name': obj.installation.tenant_name, 'tenant_id': obj.installation.tenant_id}


class CalendarIntegrationSerializer(serializers.ModelSerializer):
    """Calendar integration serializer."""
    event_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = CalendarIntegration
        fields = '__all__'
        read_only_fields = ['id', 'organization', 'client_secret', 'access_token', 'refresh_token', 'token_expires_at', 'last_synced_at', 'created', 'modified']

    def to_representation(self, instance):
        data = super().to_representation(instance)
        data.pop('client_secret', None)
        data.pop('access_token', None)
        data.pop('refresh_token', None)
        return data


class CalendarEventSerializer(serializers.ModelSerializer):
    """Calendar event serializer."""
    calendar = serializers.SerializerMethodField()
    project = ProjectSimpleSerializer(read_only=True)
    task = TaskSimpleSerializer(read_only=True)
    sprint = serializers.SerializerMethodField()

    class Meta:
        model = CalendarEvent
        fields = '__all__'
        read_only_fields = ['id', 'calendar', 'project', 'created', 'modified']

    def get_calendar(self, obj):
        return {'id': str(obj.calendar.id), 'name': obj.calendar.name, 'provider': obj.calendar.provider}

    def get_sprint(self, obj):
        if obj.sprint:
            return {'id': str(obj.sprint.id), 'name': obj.sprint.name}
        return None


class WebhookEndpointSerializer(serializers.ModelSerializer):
    """Webhook endpoint serializer."""
    project = ProjectSimpleSerializer(read_only=True)
    organization = serializers.SerializerMethodField()
    delivery_stats = serializers.SerializerMethodField()

    class Meta:
        model = WebhookEndpoint
        fields = '__all__'
        read_only_fields = ['id', 'organization', 'project', 'consecutive_failures', 'last_success_at', 'last_failure_at', 'last_failure_error', 'created', 'modified']

    def get_organization(self, obj):
        return {'id': str(obj.organization.id), 'name': obj.organization.name, 'slug': obj.organization.slug}

    def get_delivery_stats(self, obj):
        deliveries = obj.deliveries.all()
        return {
            'total': deliveries.count(),
            'sent': deliveries.filter(status=WebhookDelivery.Status.SENT).count(),
            'failed': deliveries.filter(status=WebhookDelivery.Status.FAILED).count(),
            'pending': deliveries.filter(status=WebhookDelivery.Status.PENDING).count(),
            'last_delivery': WebhookDeliverySerializer(obj.deliveries.first()).data if obj.deliveries.exists() else None,
        }


class WebhookEndpointCreateSerializer(serializers.ModelSerializer):
    """Serializer for creating webhook endpoint."""
    class Meta:
        model = WebhookEndpoint
        fields = ['name', 'url', 'secret', 'events', 'headers', 'max_retries', 'retry_interval']

    def create(self, validated_data):
        request = self.context['request']
        organization = request.organization
        project = self.context.get('project')

        validated_data['organization'] = organization
        if project:
            validated_data['project'] = project

        return super().create(validated_data)


class WebhookDeliverySerializer(serializers.ModelSerializer):
    """Webhook delivery serializer."""
    endpoint = serializers.SerializerMethodField()

    class Meta:
        model = WebhookDelivery
        fields = '__all__'
        read_only_fields = '__all__'

    def get_endpoint(self, obj):
        return {'id': str(obj.endpoint.id), 'name': obj.endpoint.name, 'url': obj.endpoint.url}


class WebhookTestSerializer(serializers.Serializer):
    """Serializer for testing webhook."""
    url = serializers.URLField()
    secret = serializers.CharField(required=False, allow_blank=True)
    payload = serializers.JSONField(default=dict)