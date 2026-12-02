"""
URLs for Accounts app.
"""
from django.urls import path, include
from rest_framework.routers import DefaultRouter
from rest_framework_nested import routers

from accounts.views import (
    UserViewSet,
    OrganizationViewSet,
    TeamViewSet,
    MembershipViewSet,
    ProjectMembershipViewSet,
    InvitationViewSet,
    APIKeyViewSet,
    AuditLogViewSet,
    UserProfileViewSet,
    CurrentUserView,
    SwitchOrganizationView,
    SwitchProjectView,
)

# Main router
router = DefaultRouter()
router.register(r'users', UserViewSet, basename='user')
router.register(r'organizations', OrganizationViewSet, basename='organization')
router.register(r'teams', TeamViewSet, basename='team')
router.register(r'memberships', MembershipViewSet, basename='membership')
router.register(r'project-memberships', ProjectMembershipViewSet, basename='project-membership')
router.register(r'invitations', InvitationViewSet, basename='invitation')
router.register(r'api-keys', APIKeyViewSet, basename='api-key')
router.register(r'audit-logs', AuditLogViewSet, basename='audit-log')
router.register(r'profiles', UserProfileViewSet, basename='profile')

# Nested routers
org_router = routers.NestedSimpleRouter(router, r'organizations', lookup='organization')
org_router.register(r'members', MembershipViewSet, basename='organization-members')
org_router.register(r'teams', TeamViewSet, basename='organization-teams')
org_router.register(r'invitations', InvitationViewSet, basename='organization-invitations')
org_router.register(r'api-keys', APIKeyViewSet, basename='organization-api-keys')
org_router.register(r'audit-logs', AuditLogViewSet, basename='organization-audit-logs')

team_router = routers.NestedSimpleRouter(org_router, r'teams', lookup='team')
team_router.register(r'members', MembershipViewSet, basename='team-members')

urlpatterns = [
    path('', include(router.urls)),
    path('', include(org_router.urls)),
    path('', include(team_router.urls)),

    # Current user
    path('me/', CurrentUserView.as_view(), name='current-user'),
    path('me/profile/', UserProfileViewSet.as_view({'get': 'retrieve', 'put': 'update', 'patch': 'partial_update'}), name='my-profile'),

    # Switch context
    path('switch-organization/', SwitchOrganizationView.as_view(), name='switch-organization'),
    path('switch-project/', SwitchProjectView.as_view(), name='switch-project'),
]