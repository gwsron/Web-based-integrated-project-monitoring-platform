"""
URLs for Integrations app.
"""
from django.urls import path, include
from rest_framework.routers import DefaultRouter
from rest_framework_nested import routers

from integrations.views import (
    IntegrationViewSet, GitRepositoryViewSet, GitCommitViewSet, GitPullRequestViewSet,
    JiraInstanceViewSet, JiraProjectViewSet, JiraIssueViewSet,
    SlackInstallationViewSet, SlackChannelViewSet,
    TeamsInstallationViewSet, TeamsChannelViewSet,
    CalendarIntegrationViewSet, CalendarEventViewSet,
    WebhookEndpointViewSet,
)

# Main router
router = DefaultRouter()
router.register(r'integrations', IntegrationViewSet, basename='integration')
router.register(r'git-repositories', GitRepositoryViewSet, basename='git-repository')
router.register(r'git-commits', GitCommitViewSet, basename='git-commit')
router.register(r'git-pull-requests', GitPullRequestViewSet, basename='git-pull-request')
router.register(r'jira-instances', JiraInstanceViewSet, basename='jira-instance')
router.register(r'jira-projects', JiraProjectViewSet, basename='jira-project')
router.register(r'jira-issues', JiraIssueViewSet, basename='jira-issue')
router.register(r'slack-installations', SlackInstallationViewSet, basename='slack-installation')
router.register(r'slack-channels', SlackChannelViewSet, basename='slack-channel')
router.register(r'teams-installations', TeamsInstallationViewSet, basename='teams-installation')
router.register(r'teams-channels', TeamsChannelViewSet, basename='teams-channel')
router.register(r'calendar-integrations', CalendarIntegrationViewSet, basename='calendar-integration')
router.register(r'calendar-events', CalendarEventViewSet, basename='calendar-event')
router.register(r'webhook-endpoints', WebhookEndpointViewSet, basename='webhook-endpoint')

# Nested routes
integration_router = routers.NestedSimpleRouter(router, r'integrations', lookup='integration')
# integration_router.register(r'sync-logs', IntegrationSyncLogViewSet, basename='integration-sync-logs')

git_router = routers.NestedSimpleRouter(router, r'git-repositories', lookup='repository')
git_router.register(r'commits', GitCommitViewSet, basename='repository-commits')
git_router.register(r'pull-requests', GitPullRequestViewSet, basename='repository-pull-requests')

jira_router = routers.NestedSimpleRouter(router, r'jira-projects', lookup='jira_project')
jira_router.register(r'issues', JiraIssueViewSet, basename='jira-project-issues')

slack_router = routers.NestedSimpleRouter(router, r'slack-installations', lookup='installation')
slack_router.register(r'channels', SlackChannelViewSet, basename='slack-installation-channels')

teams_router = routers.NestedSimpleRouter(router, r'teams-installations', lookup='installation')
teams_router.register(r'channels', TeamsChannelViewSet, basename='teams-installation-channels')

calendar_router = routers.NestedSimpleRouter(router, r'calendar-integrations', lookup='calendar')
calendar_router.register(r'events', CalendarEventViewSet, basename='calendar-integration-events')

urlpatterns = [
    path('', include(router.urls)),
    path('', include(integration_router.urls)),
    path('', include(git_router.urls)),
    path('', include(jira_router.urls)),
    path('', include(slack_router.urls)),
    path('', include(teams_router.urls)),
    path('', include(calendar_router.urls)),
]