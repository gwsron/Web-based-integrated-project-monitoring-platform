"""
Views for Accounts app.
"""
from rest_framework import viewsets, status, permissions, filters
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.parsers import MultiPartParser, FormParser, JSONParser
from django_filters.rest_framework import DjangoFilterBackend
from django.db.models import Q, Count
from django.utils import timezone

from accounts.models import (
    User, UserProfile, Organization, Membership, Team, TeamMembership,
    ProjectMembership, Invitation, APIKey, AuditLog
)
from accounts.serializers import (
    UserSerializer, UserSimpleSerializer, UserCreateSerializer, UserUpdateSerializer,
    ChangePasswordSerializer, UserProfileSerializer,
    OrganizationSerializer, OrganizationSimpleSerializer, OrganizationCreateSerializer,
    MembershipSerializer, MembershipUpdateSerializer,
    TeamSerializer, TeamMembershipSerializer,
    ProjectMembershipSerializer, ProjectMembershipUpdateSerializer,
    InvitationSerializer, InvitationCreateSerializer,
    APIKeySerializer, APIKeyCreateSerializer,
    AuditLogSerializer,
)
from core.permissions import IsOrganizationMember, IsOrganizationAdmin, IsProjectMember


class UserViewSet(viewsets.ModelViewSet):
    """ViewSet for User management."""
    queryset = User.objects.filter(is_active=True).select_related('profile')
    serializer_class = UserSerializer
    permission_classes = [permissions.IsAuthenticated]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    search_fields = ['email', 'first_name', 'last_name', 'username']
    ordering_fields = ['email', 'first_name', 'last_name', 'date_joined', 'last_activity']
    ordering = ['-date_joined']
    parser_classes = [JSONParser, MultiPartParser, FormParser]

    def get_serializer_class(self):
        if self.action == 'create':
            return UserCreateSerializer
        elif self.action in ['update', 'partial_update']:
            return UserUpdateSerializer
        return UserSerializer

    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return User.objects.filter(is_active=True).select_related('profile')

        # Return users in same organizations
        org_ids = user.organizations.filter(is_active=True).values_list('id', flat=True)
        return User.objects.filter(
            memberships__organization_id__in=org_ids,
            memberships__is_active=True,
            is_active=True
        ).distinct().select_related('profile')

    @action(detail=False, methods=['get', 'put', 'patch'])
    def me(self, request):
        """Get or update current user."""
        if request.method == 'GET':
            serializer = self.get_serializer(request.user)
            return Response(serializer.data)

        serializer = UserUpdateSerializer(request.user, data=request.data, partial=request.method == 'PATCH')
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(UserSerializer(request.user, context={'request': request}).data)

    @action(detail=False, methods=['post'])
    def change_password(self, request):
        """Change password."""
        serializer = ChangePasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        user = request.user
        if not user.check_password(serializer.validated_data['old_password']):
            return Response({'old_password': 'Current password is incorrect'}, status=status.HTTP_400_BAD_REQUEST)

        user.set_password(serializer.validated_data['new_password'])
        user.save()
        return Response({'detail': 'Password changed successfully'})

    @action(detail=False, methods=['post'])
    def regenerate_api_key(self, request):
        """Regenerate user's API key."""
        import uuid
        request.user.api_key = uuid.uuid4()
        request.user.save(update_fields=['api_key'])
        return Response({'api_key': str(request.user.api_key)})

    @action(detail=True, methods=['get'])
    def memberships(self, request, pk=None):
        """Get user's organization memberships."""
        user = self.get_object()
        memberships = user.memberships.filter(is_active=True).select_related('organization')
        serializer = MembershipSerializer(memberships, many=True, context={'request': request})
        return Response(serializer.data)

    @action(detail=True, methods=['get'])
    def projects(self, request, pk=None):
        """Get user's projects."""
        user = self.get_object()
        from projects.models import Project
        projects = Project.objects.filter(members=user, is_active=True).select_related('organization')
        from projects.serializers import ProjectSimpleSerializer
        serializer = ProjectSimpleSerializer(projects, many=True, context={'request': request})
        return Response(serializer.data)


class UserProfileViewSet(viewsets.ModelViewSet):
    """ViewSet for User Profile."""
    queryset = UserProfile.objects.select_related('user', 'manager')
    serializer_class = UserProfileSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return self.queryset.filter(user=self.request.user)

    def get_object(self):
        profile, created = UserProfile.objects.get_or_create(user=self.request.user)
        return profile


class OrganizationViewSet(viewsets.ModelViewSet):
    """ViewSet for Organization management."""
    queryset = Organization.objects.filter(is_active=True).select_related('owner')
    serializer_class = OrganizationSerializer
    permission_classes = [permissions.IsAuthenticated, IsOrganizationMember]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    search_fields = ['name', 'slug', 'description']
    ordering_fields = ['name', 'created', 'member_count', 'project_count']
    ordering = ['-created']

    def get_serializer_class(self):
        if self.action == 'create':
            return OrganizationCreateSerializer
        return OrganizationSerializer

    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return Organization.objects.filter(is_active=True).select_related('owner')

        return Organization.objects.filter(
            memberships__user=user,
            memberships__is_active=True,
            is_active=True
        ).select_related('owner').annotate(
            member_count=Count('memberships', filter=Q(memberships__is_active=True)),
            project_count=Count('projects', filter=Q(projects__is_active=True))
        )

    def perform_create(self, serializer):
        org = serializer.save(owner=self.request.user)
        Membership.objects.create(
            user=self.request.user,
            organization=org,
            role=Membership.Role.OWNER,
            joined_at=timezone.now(),
        )

    @action(detail=True, methods=['get'])
    def members(self, request, pk=None):
        """Get organization members."""
        org = self.get_object()
        memberships = org.memberships.filter(is_active=True).select_related('user')
        serializer = MembershipSerializer(memberships, many=True, context={'request': request})
        return Response(serializer.data)

    @action(detail=True, methods=['post'])
    def invite(self, request, pk=None):
        """Invite user to organization."""
        org = self.get_object()
        serializer = InvitationCreateSerializer(
            data=request.data,
            context={'request': request, 'organization': org}
        )
        serializer.is_valid(raise_exception=True)
        invitation = serializer.save()

        # TODO: Send invitation email
        # send_invitation_email(invitation)

        return Response(InvitationSerializer(invitation, context={'request': request}).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['post'])
    def accept_invitation(self, request, pk=None):
        """Accept invitation to organization."""
        org = self.get_object()
        token = request.data.get('token')

        try:
            invitation = Invitation.objects.get(
                token=token,
                organization=org,
                accepted_at__isnull=True,
                expires_at__gt=timezone.now()
            )
        except Invitation.DoesNotExist:
            return Response({'detail': 'Invalid or expired invitation'}, status=status.HTTP_400_BAD_REQUEST)

        # Create membership
        membership, created = Membership.objects.get_or_create(
            user=request.user,
            organization=org,
            defaults={
                'role': invitation.role,
                'invited_by': invitation.invited_by,
                'joined_at': timezone.now(),
            }
        )

        invitation.accepted_at = timezone.now()
        invitation.accepted_by = request.user
        invitation.save()

        return Response(MembershipSerializer(membership, context={'request': request}).data)

    @action(detail=True, methods=['delete'])
    def leave(self, request, pk=None):
        """Leave organization."""
        org = self.get_object()

        if org.owner == request.user:
            return Response({'detail': 'Owner cannot leave organization. Transfer ownership first.'}, status=status.HTTP_400_BAD_REQUEST)

        membership = org.memberships.filter(user=request.user, is_active=True).first()
        if membership:
            membership.is_active = False
            membership.save()

        return Response({'detail': 'Left organization successfully'})

    @action(detail=True, methods=['post'])
    def transfer_ownership(self, request, pk=None):
        """Transfer organization ownership."""
        org = self.get_object()

        if org.owner != request.user:
            return Response({'detail': 'Only owner can transfer ownership'}, status=status.HTTP_403_FORBIDDEN)

        new_owner_id = request.data.get('user_id')
        try:
            new_owner = User.objects.get(id=new_owner_id)
            membership = org.memberships.get(user=new_owner, is_active=True)
        except (User.DoesNotExist, Membership.DoesNotExist):
            return Response({'detail': 'User not found or not a member'}, status=status.HTTP_400_BAD_REQUEST)

        # Update owner
        old_owner = org.owner
        org.owner = new_owner
        org.save()

        # Update memberships
        Membership.objects.filter(organization=org, user=old_owner).update(role=Membership.Role.ADMIN)
        membership.role = Membership.Role.OWNER
        membership.save()

        return Response({'detail': 'Ownership transferred successfully'})


class TeamViewSet(viewsets.ModelViewSet):
    """ViewSet for Team management."""
    queryset = Team.objects.filter(is_active=True).prefetch_related('leads', 'members')
    serializer_class = TeamSerializer
    permission_classes = [permissions.IsAuthenticated, IsOrganizationMember]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    search_fields = ['name', 'slug', 'description']
    ordering_fields = ['name', 'created']
    ordering = ['name']

    def get_queryset(self):
        user = self.request.user
        org_id = self.request.query_params.get('organization') or getattr(request, 'organization', None)
        if org_id:
            return Team.objects.filter(organization_id=org_id, is_active=True).prefetch_related('leads', 'members')

        org_ids = user.organizations.filter(is_active=True).values_list('id', flat=True)
        return Team.objects.filter(organization_id__in=org_ids, is_active=True).prefetch_related('leads', 'members')

    def perform_create(self, serializer):
        org = self.get_organization()
        serializer.save(organization=org)

    def get_organization(self):
        org_id = self.request.data.get('organization') or self.request.query_params.get('organization')
        if not org_id and hasattr(self.request, 'organization'):
            org_id = self.request.organization.id
        return Organization.objects.get(id=org_id)

    @action(detail=True, methods=['get', 'post', 'delete'])
    def members(self, request, pk=None):
        """Manage team members."""
        team = self.get_object()

        if request.method == 'GET':
            memberships = team.team_memberships.filter(is_active=True).select_related('user')
            serializer = TeamMembershipSerializer(memberships, many=True, context={'request': request})
            return Response(serializer.data)

        elif request.method == 'POST':
            serializer = TeamMembershipSerializer(data=request.data, context={'request': request, 'team': team})
            serializer.is_valid(raise_exception=True)
            serializer.save(team=team)
            return Response(serializer.data, status=status.HTTP_201_CREATED)

        elif request.method == 'DELETE':
            user_id = request.data.get('user_id')
            membership = team.team_memberships.filter(user_id=user_id, is_active=True).first()
            if membership:
                membership.is_active = False
                membership.save()
                return Response({'detail': 'Member removed'})
            return Response({'detail': 'Member not found'}, status=status.HTTP_404_NOT_FOUND)


class MembershipViewSet(viewsets.ModelViewSet):
    """ViewSet for Organization Membership."""
    queryset = Membership.objects.filter(is_active=True).select_related('user', 'organization')
    serializer_class = MembershipSerializer
    permission_classes = [permissions.IsAuthenticated, IsOrganizationAdmin]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ['organization', 'role', 'is_active']
    ordering_fields = ['created', 'joined_at']
    ordering = ['-created']

    def get_serializer_class(self):
        if self.action in ['update', 'partial_update']:
            return MembershipUpdateSerializer
        return MembershipSerializer

    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return self.queryset

        org_ids = user.organizations.filter(is_active=True).values_list('id', flat=True)
        return self.queryset.filter(organization_id__in=org_ids)

    @action(detail=True, methods=['post'])
    def activate(self, request, pk=None):
        """Activate membership."""
        membership = self.get_object()
        membership.is_active = True
        membership.joined_at = timezone.now()
        membership.save()
        return Response(MembershipSerializer(membership, context={'request': request}).data)

    @action(detail=True, methods=['post'])
    def deactivate(self, request, pk=None):
        """Deactivate membership."""
        membership = self.get_object()
        if membership.role == Membership.Role.OWNER:
            return Response({'detail': 'Cannot deactivate owner'}, status=status.HTTP_400_BAD_REQUEST)
        membership.is_active = False
        membership.save()
        return Response({'detail': 'Membership deactivated'})


class ProjectMembershipViewSet(viewsets.ModelViewSet):
    """ViewSet for Project Membership."""
    queryset = ProjectMembership.objects.filter(is_active=True).select_related('user', 'project')
    serializer_class = ProjectMembershipSerializer
    permission_classes = [permissions.IsAuthenticated]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ['project', 'role', 'is_active']
    ordering_fields = ['joined_at']
    ordering = ['-joined_at']

    def get_serializer_class(self):
        if self.action in ['update', 'partial_update']:
            return ProjectMembershipUpdateSerializer
        return ProjectMembershipSerializer

    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return self.queryset

        # Return memberships for projects user has access to
        from projects.models import Project
        project_ids = Project.objects.filter(members=user, is_active=True).values_list('id', flat=True)
        return self.queryset.filter(project_id__in=project_ids)


class InvitationViewSet(viewsets.ReadOnlyModelViewSet):
    """ViewSet for Invitations."""
    queryset = Invitation.objects.select_related('organization', 'project', 'team', 'invited_by', 'accepted_by')
    serializer_class = InvitationSerializer
    permission_classes = [permissions.IsAuthenticated, IsOrganizationMember]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ['organization', 'project', 'team', 'type']
    ordering = ['-created']

    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return self.queryset

        org_ids = user.organizations.filter(is_active=True).values_list('id', flat=True)
        return self.queryset.filter(organization_id__in=org_ids)


class APIKeyViewSet(viewsets.ModelViewSet):
    """ViewSet for API Keys."""
    queryset = APIKey.objects.filter(is_active=True).select_related('organization', 'created_by')
    serializer_class = APIKeySerializer
    permission_classes = [permissions.IsAuthenticated, IsOrganizationAdmin]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ['organization', 'is_active']
    ordering = ['-created']

    def get_serializer_class(self):
        if self.action == 'create':
            return APIKeyCreateSerializer
        return APIKeySerializer

    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return self.queryset

        org_ids = user.organizations.filter(is_active=True).values_list('id', flat=True)
        return self.queryset.filter(organization_id__in=org_ids)

    def perform_create(self, serializer):
        org = Organization.objects.get(id=self.request.data.get('organization'))
        serializer.save(organization=org, created_by=self.request.user)

    @action(detail=True, methods=['post'])
    def revoke(self, request, pk=None):
        """Revoke API key."""
        api_key = self.get_object()
        api_key.is_active = False
        api_key.save()
        return Response({'detail': 'API key revoked'})

    @action(detail=True, methods=['get'])
    def regenerate(self, request, pk=None):
        """Regenerate API key (returns new key)."""
        api_key = self.get_object()
        import secrets, hashlib
        key = f'pm_{secrets.token_urlsafe(32)}'
        api_key.key_hash = hashlib.sha256(key.encode()).hexdigest()
        api_key.key_prefix = key[:8]
        api_key.save()
        return Response({'key': key, 'key_prefix': api_key.key_prefix})


class AuditLogViewSet(viewsets.ReadOnlyModelViewSet):
    """ViewSet for Audit Logs."""
    queryset = AuditLog.objects.select_related('user', 'organization', 'project')
    serializer_class = AuditLogSerializer
    permission_classes = [permissions.IsAuthenticated, IsOrganizationAdmin]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ['organization', 'project', 'user', 'action', 'resource_type']
    ordering = ['-created']

    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return self.queryset

        org_ids = user.organizations.filter(is_active=True).values_list('id', flat=True)
        return self.queryset.filter(organization_id__in=org_ids)


class CurrentUserView(viewsets.ViewSet):
    """Get current user info."""
    permission_classes = [permissions.IsAuthenticated]

    def list(self, request):
        serializer = UserSerializer(request.user, context={'request': request})
        return Response(serializer.data)


class SwitchOrganizationView(viewsets.ViewSet):
    """Switch current organization."""
    permission_classes = [permissions.IsAuthenticated]

    def create(self, request):
        org_id = request.data.get('organization_id')
        if not org_id:
            return Response({'detail': 'organization_id required'}, status=status.HTTP_400_BAD_REQUEST)

        from accounts.models import Organization
        try:
            org = Organization.objects.get(id=org_id, memberships__user=request.user, memberships__is_active=True, is_active=True)
        except Organization.DoesNotExist:
            return Response({'detail': 'Organization not found'}, status=status.HTTP_404_NOT_FOUND)

        request.session['current_organization_id'] = str(org.id)
        return Response({'organization': OrganizationSimpleSerializer(org, context={'request': request}).data})


class SwitchProjectView(viewsets.ViewSet):
    """Switch current project."""
    permission_classes = [permissions.IsAuthenticated]

    def create(self, request):
        project_id = request.data.get('project_id')
        if not project_id:
            return Response({'detail': 'project_id required'}, status=status.HTTP_400_BAD_REQUEST)

        from projects.models import Project
        try:
            project = Project.objects.get(
                id=project_id,
                organization=request.organization,
                members=request.user,
                is_active=True
            )
        except Project.DoesNotExist:
            return Response({'detail': 'Project not found'}, status=status.HTTP_404_NOT_FOUND)

        request.session['current_project_id'] = str(project.id)
        from projects.serializers import ProjectSimpleSerializer
        return Response({'project': ProjectSimpleSerializer(project, context={'request': request}).data})