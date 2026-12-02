"""
Custom permissions for Accounts app.
"""
from rest_framework import permissions
from accounts.models import Membership, ProjectMembership


class IsOrganizationMember(permissions.BasePermission):
    """Check if user is a member of the organization."""

    def has_permission(self, request, view):
        if not request.user.is_authenticated:
            return False

        # Superusers have access to everything
        if request.user.is_superuser:
            return True

        # Check organization from request or view
        org = getattr(request, 'organization', None)
        if not org and hasattr(view, 'get_organization'):
            org = view.get_organization()

        if not org:
            # Try to get from URL kwargs
            org_id = view.kwargs.get('organization_pk') or view.kwargs.get('organization_id')
            if org_id:
                from accounts.models import Organization
                try:
                    org = Organization.objects.get(id=org_id)
                except Organization.DoesNotExist:
                    return False

        if org:
            return request.user.memberships.filter(organization=org, is_active=True).exists()

        return True  # Allow if no specific organization (e.g., list all user's orgs)

    def has_object_permission(self, request, view, obj):
        # Check if object belongs to an organization user is member of
        if hasattr(obj, 'organization'):
            return request.user.memberships.filter(organization=obj.organization, is_active=True).exists()
        elif isinstance(obj, Membership):
            return request.user.memberships.filter(organization=obj.organization, is_active=True).exists()
        return True


class IsOrganizationAdmin(permissions.BasePermission):
    """Check if user is admin/owner of the organization."""

    def has_permission(self, request, view):
        if not request.user.is_authenticated:
            return False

        if request.user.is_superuser:
            return True

        org = getattr(request, 'organization', None)
        if not org:
            org_id = view.kwargs.get('organization_pk') or view.kwargs.get('organization_id')
            if org_id:
                from accounts.models import Organization
                try:
                    org = Organization.objects.get(id=org_id)
                except Organization.DoesNotExist:
                    return False

        if org:
            membership = request.user.memberships.filter(organization=org, is_active=True).first()
            return membership and membership.role in [Membership.Role.OWNER, Membership.Role.ADMIN]

        return False


class IsOrganizationOwner(permissions.BasePermission):
    """Check if user is owner of the organization."""

    def has_permission(self, request, view):
        if not request.user.is_authenticated:
            return False

        if request.user.is_superuser:
            return True

        org = getattr(request, 'organization', None)
        if not org:
            org_id = view.kwargs.get('organization_pk') or view.kwargs.get('organization_id')
            if org_id:
                from accounts.models import Organization
                try:
                    org = Organization.objects.get(id=org_id)
                except Organization.DoesNotExist:
                    return False

        if org:
            return org.owner == request.user

        return False


class IsProjectMember(permissions.BasePermission):
    """Check if user is a member of the project."""

    def has_permission(self, request, view):
        if not request.user.is_authenticated:
            return False

        if request.user.is_superuser:
            return True

        project = getattr(request, 'project', None)
        if not project:
            project_id = view.kwargs.get('project_pk') or view.kwargs.get('project_id')
            if project_id:
                from projects.models import Project
                try:
                    project = Project.objects.get(id=project_id)
                except Project.DoesNotExist:
                    return False

        if project:
            return project.members.filter(id=request.user.id).exists()

        return True

    def has_object_permission(self, request, view, obj):
        if hasattr(obj, 'project'):
            return obj.project.members.filter(id=request.user.id).exists()
        elif isinstance(obj, ProjectMembership):
            return obj.project.members.filter(id=request.user.id).exists()
        return True


class IsProjectManager(permissions.BasePermission):
    """Check if user is manager/owner/admin of the project."""

    def has_permission(self, request, view):
        if not request.user.is_authenticated:
            return False

        if request.user.is_superuser:
            return True

        project = getattr(request, 'project', None)
        if not project:
            project_id = view.kwargs.get('project_pk') or view.kwargs.get('project_id')
            if project_id:
                from projects.models import Project
                try:
                    project = Project.objects.get(id=project_id)
                except Project.DoesNotExist:
                    return False

        if project:
            pm = ProjectMembership.objects.filter(project=project, user=request.user, is_active=True).first()
            if pm:
                return pm.role in [ProjectMembership.Role.OWNER, ProjectMembership.Role.ADMIN, ProjectMembership.Role.MANAGER]

            # Check organization role
            if project.organization:
                membership = request.user.memberships.filter(organization=project.organization, is_active=True).first()
                if membership:
                    return membership.role in [Membership.Role.OWNER, Membership.Role.ADMIN]

        return False


class CanManageProjectMembers(permissions.BasePermission):
    """Check if user can manage project members."""

    def has_permission(self, request, view):
        if not request.user.is_authenticated:
            return False

        if request.user.is_superuser:
            return True

        project = getattr(request, 'project', None)
        if not project:
            project_id = view.kwargs.get('project_pk') or view.kwargs.get('project_id')
            if project_id:
                from projects.models import Project
                try:
                    project = Project.objects.get(id=project_id)
                except Project.DoesNotExist:
                    return False

        if project:
            pm = ProjectMembership.objects.filter(project=project, user=request.user, is_active=True).first()
            if pm and pm.can_manage_members:
                return True

            # Check organization role
            if project.organization:
                membership = request.user.memberships.filter(organization=project.organization, is_active=True).first()
                if membership:
                    return membership.role in [Membership.Role.OWNER, Membership.Role.ADMIN]

        return False


class CanViewProjectReports(permissions.BasePermission):
    """Check if user can view project reports."""

    def has_permission(self, request, view):
        if not request.user.is_authenticated:
            return False

        if request.user.is_superuser:
            return True

        project = getattr(request, 'project', None)
        if not project:
            project_id = view.kwargs.get('project_pk') or view.kwargs.get('project_id')
            if project_id:
                from projects.models import Project
                try:
                    project = Project.objects.get(id=project_id)
                except Project.DoesNotExist:
                    return False

        if project:
            pm = ProjectMembership.objects.filter(project=project, user=request.user, is_active=True).first()
            if pm and pm.can_view_reports:
                return True

        return False


class CanManageProjectFinance(permissions.BasePermission):
    """Check if user can manage project finance."""

    def has_permission(self, request, view):
        if not request.user.is_authenticated:
            return False

        if request.user.is_superuser:
            return True

        project = getattr(request, 'project', None)
        if not project:
            project_id = view.kwargs.get('project_pk') or view.kwargs.get('project_id')
            if project_id:
                from projects.models import Project
                try:
                    project = Project.objects.get(id=project_id)
                except Project.DoesNotExist:
                    return False

        if project:
            pm = ProjectMembership.objects.filter(project=project, user=request.user, is_active=True).first()
            if pm and pm.can_manage_finance:
                return True

        return False


class IsTeamMember(permissions.BasePermission):
    """Check if user is a member of the team."""

    def has_permission(self, request, view):
        if not request.user.is_authenticated:
            return False

        if request.user.is_superuser:
            return True

        team = getattr(request, 'team', None)
        if not team:
            team_id = view.kwargs.get('team_pk') or view.kwargs.get('team_id')
            if team_id:
                from accounts.models import Team
                try:
                    team = Team.objects.get(id=team_id)
                except Team.DoesNotExist:
                    return False

        if team:
            return team.members.filter(id=request.user.id).exists()

        return True


class IsTeamLead(permissions.BasePermission):
    """Check if user is a lead of the team."""

    def has_permission(self, request, view):
        if not request.user.is_authenticated:
            return False

        if request.user.is_superuser:
            return True

        team = getattr(request, 'team', None)
        if not team:
            team_id = view.kwargs.get('team_pk') or view.kwargs.get('team_id')
            if team_id:
                from accounts.models import Team
                try:
                    team = Team.objects.get(id=team_id)
                except Team.DoesNotExist:
                    return False

        if team:
            return team.leads.filter(id=request.user.id).exists()

        return False


# Import models at bottom
from accounts.models import Organization, ProjectMembership
from projects.models import Project