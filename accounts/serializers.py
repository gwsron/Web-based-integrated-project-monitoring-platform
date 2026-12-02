"""
Serializers for Accounts app.
"""
from rest_framework import serializers
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.utils import timezone

from accounts.models import (
    User, UserProfile, Organization, Membership, Team, TeamMembership,
    ProjectMembership, Invitation, APIKey, AuditLog
)

User = get_user_model()


class UserSerializer(serializers.ModelSerializer):
    """User serializer."""
    full_name = serializers.CharField(source='get_full_name', read_only=True)
    avatar_url = serializers.CharField(read_only=True)
    organizations = serializers.SerializerMethodField()
    current_organization = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            'id', 'email', 'first_name', 'last_name', 'full_name',
            'avatar', 'avatar_url', 'bio', 'phone', 'timezone', 'locale', 'theme',
            'role', 'is_verified', 'last_activity', 'date_joined',
            'email_notifications', 'push_notifications', 'weekly_digest', 'daily_summary',
            'two_factor_enabled', 'api_key',
            'organizations', 'current_organization',
            'created', 'modified',
        ]
        read_only_fields = ['id', 'role', 'is_verified', 'last_activity', 'date_joined', 'api_key', 'created', 'modified']

    def get_organizations(self, obj):
        orgs = obj.organizations.filter(is_active=True)[:10]
        return OrganizationSimpleSerializer(orgs, many=True, context=self.context).data

    def get_current_organization(self, obj):
        request = self.context.get('request')
        if request and hasattr(request, 'organization') and request.organization:
            return OrganizationSimpleSerializer(request.organization, context=self.context).data
        return None


class UserSimpleSerializer(serializers.ModelSerializer):
    """Simple user serializer for nested representations."""
    full_name = serializers.CharField(source='get_full_name', read_only=True)
    avatar_url = serializers.CharField(read_only=True)

    class Meta:
        model = User
        fields = ['id', 'email', 'first_name', 'last_name', 'full_name', 'avatar_url', 'role']


class UserCreateSerializer(serializers.ModelSerializer):
    """Serializer for creating users."""
    password = serializers.CharField(write_only=True, validators=[validate_password])
    password_confirm = serializers.CharField(write_only=True)

    class Meta:
        model = User
        fields = ['email', 'first_name', 'last_name', 'password', 'password_confirm', 'timezone', 'locale']

    def validate(self, attrs):
        if attrs['password'] != attrs['password_confirm']:
            raise serializers.ValidationError({'password_confirm': 'Passwords do not match'})
        return attrs

    def create(self, validated_data):
        validated_data.pop('password_confirm')
        user = User.objects.create_user(**validated_data)
        return user


class UserUpdateSerializer(serializers.ModelSerializer):
    """Serializer for updating user profile."""
    class Meta:
        model = User
        fields = [
            'first_name', 'last_name', 'avatar', 'bio', 'phone',
            'timezone', 'locale', 'theme',
            'email_notifications', 'push_notifications', 'weekly_digest', 'daily_summary',
        ]


class ChangePasswordSerializer(serializers.Serializer):
    """Serializer for changing password."""
    old_password = serializers.CharField(required=True)
    new_password = serializers.CharField(required=True, validators=[validate_password])
    new_password_confirm = serializers.CharField(required=True)

    def validate(self, attrs):
        if attrs['new_password'] != attrs['new_password_confirm']:
            raise serializers.ValidationError({'new_password_confirm': 'Passwords do not match'})
        return attrs


class UserProfileSerializer(serializers.ModelSerializer):
    """User profile serializer."""
    user = UserSimpleSerializer(read_only=True)
    manager = UserSimpleSerializer(read_only=True)
    manager_id = serializers.UUIDField(write_only=True, required=False, allow_null=True)

    class Meta:
        model = UserProfile
        fields = '__all__'
        read_only_fields = ['id', 'user', 'created', 'modified']


class OrganizationSerializer(serializers.ModelSerializer):
    """Organization serializer."""
    owner = UserSimpleSerializer(read_only=True)
    member_count = serializers.IntegerField(read_only=True)
    project_count = serializers.IntegerField(read_only=True)
    can_add_member = serializers.BooleanField(read_only=True)
    can_create_project = serializers.BooleanField(read_only=True)
    user_role = serializers.SerializerMethodField()
    user_membership = serializers.SerializerMethodField()

    class Meta:
        model = Organization
        fields = [
            'id', 'name', 'slug', 'description', 'logo',
            'owner', 'plan', 'plan_expires_at',
            'max_members', 'max_projects', 'max_storage_gb',
            'default_project_visibility', 'require_2fa', 'allow_sso', 'sso_provider',
            'verified_domain', 'domain_verified_at',
            'member_count', 'project_count', 'can_add_member', 'can_create_project',
            'user_role', 'user_membership',
            'is_active', 'created', 'modified',
        ]
        read_only_fields = ['id', 'owner', 'plan', 'plan_expires_at', 'created', 'modified']

    def get_user_role(self, obj):
        request = self.context.get('request')
        if request and request.user.is_authenticated:
            return obj.memberships.filter(user=request.user, is_active=True).first().role if obj.memberships.filter(user=request.user, is_active=True).exists() else None
        return None

    def get_user_membership(self, obj):
        request = self.context.get('request')
        if request and request.user.is_authenticated:
            membership = obj.memberships.filter(user=request.user, is_active=True).first()
            if membership:
                return MembershipSerializer(membership, context=self.context).data
        return None


class OrganizationSimpleSerializer(serializers.ModelSerializer):
    """Simple organization serializer."""
    class Meta:
        model = Organization
        fields = ['id', 'name', 'slug', 'logo', 'plan']


class OrganizationCreateSerializer(serializers.ModelSerializer):
    """Serializer for creating organization."""
    class Meta:
        model = Organization
        fields = ['name', 'slug', 'description', 'logo']

    def validate_slug(self, value):
        if Organization.objects.filter(slug=value).exists():
            raise serializers.ValidationError('This slug is already taken')
        return value

    def create(self, validated_data):
        user = self.context['request'].user
        org = Organization.objects.create(owner=user, **validated_data)
        # Create owner membership
        Membership.objects.create(
            user=user,
            organization=org,
            role=Membership.Role.OWNER,
            joined_at=timezone.now(),
        )
        return org


class MembershipSerializer(serializers.ModelSerializer):
    """Membership serializer."""
    user = UserSimpleSerializer(read_only=True)
    user_id = serializers.UUIDField(write_only=True)
    invited_by = UserSimpleSerializer(read_only=True)

    class Meta:
        model = Membership
        fields = [
            'id', 'user', 'user_id', 'organization', 'role',
            'invited_by', 'invited_at', 'joined_at', 'is_active',
            'created', 'modified',
        ]
        read_only_fields = ['id', 'organization', 'invited_by', 'invited_at', 'joined_at', 'created', 'modified']


class MembershipUpdateSerializer(serializers.ModelSerializer):
    """Serializer for updating membership."""
    class Meta:
        model = Membership
        fields = ['role', 'is_active']


class TeamSerializer(serializers.ModelSerializer):
    """Team serializer."""
    leads = UserSimpleSerializer(many=True, read_only=True)
    lead_ids = serializers.ListField(child=serializers.UUIDField(), write_only=True, required=False)
    member_count = serializers.IntegerField(read_only=True)
    members = serializers.SerializerMethodField()

    class Meta:
        model = Team
        fields = [
            'id', 'name', 'slug', 'description', 'avatar',
            'organization', 'leads', 'lead_ids', 'member_count', 'members',
            'is_active', 'created', 'modified',
        ]
        read_only_fields = ['id', 'organization', 'created', 'modified']

    def get_members(self, obj):
        memberships = obj.team_memberships.filter(is_active=True).select_related('user')
        return TeamMembershipSerializer(memberships, many=True, context=self.context).data

    def create(self, validated_data):
        lead_ids = validated_data.pop('lead_ids', [])
        team = super().create(validated_data)
        if lead_ids:
            team.leads.set(lead_ids)
        return team

    def update(self, instance, validated_data):
        lead_ids = validated_data.pop('lead_ids', None)
        if lead_ids is not None:
            instance.leads.set(lead_ids)
        return super().update(instance, validated_data)


class TeamMembershipSerializer(serializers.ModelSerializer):
    """Team membership serializer."""
    user = UserSimpleSerializer(read_only=True)
    user_id = serializers.UUIDField(write_only=True)

    class Meta:
        model = TeamMembership
        fields = ['id', 'user', 'user_id', 'team', 'role', 'is_active', 'created', 'modified']
        read_only_fields = ['id', 'team', 'created', 'modified']


class ProjectMembershipSerializer(serializers.ModelSerializer):
    """Project membership serializer."""
    user = UserSimpleSerializer(read_only=True)
    user_id = serializers.UUIDField(write_only=True)

    class Meta:
        model = ProjectMembership
        fields = [
            'id', 'user', 'user_id', 'project', 'role',
            'can_view', 'can_edit', 'can_manage_tasks', 'can_manage_sprints',
            'can_manage_members', 'can_manage_settings', 'can_view_reports', 'can_manage_finance',
            'notify_on_assign', 'notify_on_mention', 'notify_on_comment', 'notify_on_status_change',
            'is_active', 'joined_at', 'created', 'modified',
        ]
        read_only_fields = ['id', 'project', 'joined_at', 'created', 'modified']


class ProjectMembershipUpdateSerializer(serializers.ModelSerializer):
    """Serializer for updating project membership."""
    class Meta:
        model = ProjectMembership
        fields = [
            'role', 'can_view', 'can_edit', 'can_manage_tasks', 'can_manage_sprints',
            'can_manage_members', 'can_manage_settings', 'can_view_reports', 'can_manage_finance',
            'notify_on_assign', 'notify_on_mention', 'notify_on_comment', 'notify_on_status_change',
            'is_active',
        ]


class InvitationSerializer(serializers.ModelSerializer):
    """Invitation serializer."""
    invited_by = UserSimpleSerializer(read_only=True)
    accepted_by = UserSimpleSerializer(read_only=True)
    organization = OrganizationSimpleSerializer(read_only=True)
    project = serializers.SerializerMethodField()
    team = serializers.SerializerMethodField()
    is_expired = serializers.BooleanField(read_only=True)
    is_valid = serializers.BooleanField(read_only=True)

    class Meta:
        model = Invitation
        fields = [
            'id', 'email', 'type', 'organization', 'project', 'team',
            'role', 'invited_by', 'token', 'expires_at',
            'accepted_at', 'accepted_by', 'is_expired', 'is_valid',
            'created', 'modified',
        ]
        read_only_fields = ['id', 'token', 'invited_by', 'accepted_at', 'accepted_by', 'created', 'modified']

    def get_project(self, obj):
        if obj.project:
            from projects.serializers import ProjectSimpleSerializer
            return ProjectSimpleSerializer(obj.project, context=self.context).data
        return None

    def get_team(self, obj):
        if obj.team:
            return {'id': str(obj.team.id), 'name': obj.team.name}
        return None


class InvitationCreateSerializer(serializers.ModelSerializer):
    """Serializer for creating invitation."""
    class Meta:
        model = Invitation
        fields = ['email', 'type', 'role', 'project', 'team']

    def validate(self, attrs):
        # Check if user already has membership
        email = attrs['email']
        org = self.context['organization']

        # Check existing user
        if User.objects.filter(email__iexact=email, memberships__organization=org, memberships__is_active=True).exists():
            raise serializers.ValidationError('User is already a member of this organization')

        # Check pending invitation
        if Invitation.objects.filter(email__iexact=email, organization=org, accepted_at__isnull=True, expires_at__gt=timezone.now()).exists():
            raise serializers.ValidationError('An invitation is already pending for this email')

        return attrs

    def create(self, validated_data):
        request = self.context['request']
        org = self.context['organization']
        invitation = Invitation.objects.create(
            organization=org,
            invited_by=request.user,
            expires_at=timezone.now() + timezone.timedelta(days=7),
            **validated_data,
        )
        return invitation


class APIKeySerializer(serializers.ModelSerializer):
    """API key serializer."""
    created_by = UserSimpleSerializer(read_only=True)
    key = serializers.CharField(read_only=True)  # Only shown on creation

    class Meta:
        model = APIKey
        fields = [
            'id', 'name', 'organization', 'created_by', 'key_prefix', 'key',
            'scopes', 'last_used_at', 'usage_count', 'expires_at', 'is_active',
            'created', 'modified',
        ]
        read_only_fields = ['id', 'organization', 'created_by', 'key_prefix', 'key', 'last_used_at', 'usage_count', 'created', 'modified']


class APIKeyCreateSerializer(serializers.ModelSerializer):
    """Serializer for creating API key."""
    class Meta:
        model = APIKey
        fields = ['name', 'scopes', 'expires_at']

    def create(self, validated_data):
        request = self.context['request']
        org = self.context['organization']

        # Generate key
        import secrets
        key = f'pm_{secrets.token_urlsafe(32)}'
        key_hash = hashlib.sha256(key.encode()).hexdigest()
        key_prefix = key[:8]

        api_key = APIKey.objects.create(
            organization=org,
            created_by=request.user,
            key_hash=key_hash,
            key_prefix=key_prefix,
            **validated_data,
        )
        # Store full key temporarily for response
        api_key._full_key = key
        return api_key


class AuditLogSerializer(serializers.ModelSerializer):
    """Audit log serializer."""
    user = UserSimpleSerializer(read_only=True)
    organization = OrganizationSimpleSerializer(read_only=True)
    project = serializers.SerializerMethodField()

    class Meta:
        model = AuditLog
        fields = '__all__'
        read_only_fields = '__all__'

    def get_project(self, obj):
        if obj.project:
            from projects.serializers import ProjectSimpleSerializer
            return ProjectSimpleSerializer(obj.project, context=self.context).data
        return None


# Import hashlib at top
import hashlib