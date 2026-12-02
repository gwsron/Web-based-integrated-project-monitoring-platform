"""
Account models for Project Monitoring Platform.
User, Organization, Team, Membership, Roles, and Permissions.
"""
import uuid
from django.db import models
from django.contrib.auth.models import AbstractUser, BaseUserManager, PermissionsMixin
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from django.conf import settings
from model_utils.models import TimeStampedModel
from simple_history.models import HistoricalRecords
from core.models import UUIDModel, SoftDeleteModel, OwnedModel


class UserManager(BaseUserManager):
    """Custom user manager."""

    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError(_('Email is required'))
        email = self.normalize_email(email)
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        extra_fields.setdefault('is_active', True)
        extra_fields.setdefault('role', User.Role.ADMIN)

        if extra_fields.get('is_staff') is not True:
            raise ValueError(_('Superuser must have is_staff=True.'))
        if extra_fields.get('is_superuser') is not True:
            raise ValueError(_('Superuser must have is_superuser=True.'))

        return self.create_user(email, password, **extra_fields)


class User(AbstractUser, UUIDModel, TimeStampedModel):
    """Custom user model using email as username."""

    class Role(models.TextChoices):
        ADMIN = 'admin', _('Admin')
        MANAGER = 'manager', _('Manager')
        MEMBER = 'member', _('Member')
        VIEWER = 'viewer', _('Viewer')
        GUEST = 'guest', _('Guest')

    class Theme(models.TextChoices):
        LIGHT = 'light', _('Light')
        DARK = 'dark', _('Dark')
        SYSTEM = 'system', _('System')

    # Remove username field
    username = None
    email = models.EmailField(_('email address'), unique=True)

    # Profile fields
    avatar = models.ImageField(_('avatar'), upload_to='avatars/', blank=True, null=True)
    bio = models.TextField(_('bio'), blank=True)
    phone = models.CharField(_('phone'), max_length=30, blank=True)
    timezone = models.CharField(_('timezone'), max_length=50, default='UTC')
    locale = models.CharField(_('locale'), max_length=10, default='en')
    theme = models.CharField(_('theme'), max_length=10, choices=Theme.choices, default=Theme.SYSTEM)

    # Role & status
    role = models.CharField(_('role'), max_length=20, choices=Role.choices, default=Role.MEMBER)
    is_verified = models.BooleanField(_('verified'), default=False)
    last_activity = models.DateTimeField(_('last activity'), null=True, blank=True)

    # Preferences
    email_notifications = models.BooleanField(_('email notifications'), default=True)
    push_notifications = models.BooleanField(_('push notifications'), default=True)
    weekly_digest = models.BooleanField(_('weekly digest'), default=True)
    daily_summary = models.BooleanField(_('daily summary'), default=False)

    # 2FA
    two_factor_enabled = models.BooleanField(_('2FA enabled'), default=False)
    two_factor_secret = models.CharField(_('2FA secret'), max_length=32, blank=True)
    backup_codes = models.JSONField(_('backup codes'), default=list, blank=True)

    # API
    api_key = models.UUIDField(_('API key'), default=uuid.uuid4, editable=False, unique=True)

    objects = UserManager()

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = []

    history = HistoricalRecords(excluded_fields=['password', 'last_login'])

    class Meta:
        verbose_name = _('user')
        verbose_name_plural = _('users')
        ordering = ['-created']
        indexes = [
            models.Index(fields=['email']),
            models.Index(fields=['is_active', 'role']),
        ]

    def __str__(self):
        return self.get_full_name() or self.email

    def get_full_name(self):
        return f'{self.first_name} {self.last_name}'.strip()

    @property
    def avatar_url(self):
        if self.avatar:
            return self.avatar.url
        # Generate default avatar URL (using UI Avatars or similar)
        name = self.get_full_name() or self.email.split('@')[0]
        return f'https://ui-avatars.com/api/?name={name}&background=random&color=fff&size=128'

    @property
    def organizations(self):
        return Organization.objects.filter(memberships__user=self, memberships__is_active=True)

    @property
    def owned_organizations(self):
        return Organization.objects.filter(owner=self)

    def has_organization_access(self, organization):
        return self.memberships.filter(organization=organization, is_active=True).exists()

    def get_organization_role(self, organization):
        try:
            return self.memberships.get(organization=organization, is_active=True).role
        except Membership.DoesNotExist:
            return None

    def can_manage_organization(self, organization):
        role = self.get_organization_role(organization)
        return role in [Membership.Role.OWNER, Membership.Role.ADMIN]

    def can_manage_project(self, project):
        # Check project membership
        from accounts.models import ProjectMembership
        pm = ProjectMembership.objects.filter(project=project, user=self, is_active=True).first()
        if pm:
            return pm.role in [ProjectMembership.Role.OWNER, ProjectMembership.Role.ADMIN, ProjectMembership.Role.MANAGER]

        # Check organization role
        if project.organization:
            return self.can_manage_organization(project.organization)

        return False


class UserProfile(TimeStampedModel, UUIDModel):
    """Extended user profile."""

    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name='profile',
    )

    # Skills & expertise
    skills = models.JSONField(_('skills'), default=list, blank=True)
    certifications = models.JSONField(_('certifications'), default=list, blank=True)

    # Work info
    department = models.CharField(_('department'), max_length=100, blank=True)
    title = models.CharField(_('title'), max_length=100, blank=True)
    manager = models.ForeignKey(
        'self',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='direct_reports',
    )
    hire_date = models.DateField(_('hire date'), null=True, blank=True)

    # Availability
    work_hours_start = models.TimeField(_('work hours start'), default='09:00')
    work_hours_end = models.TimeField(_('work hours end'), default='17:00')
    work_days = models.JSONField(_('work days'), default=[0, 1, 2, 3, 4])  # Mon-Fri
    capacity_hours_per_week = models.DecimalField(_('capacity hours/week'), max_digits=4, decimal_places=1, default=40.0)

    # Notification preferences (granular)
    notify_on_assign = models.BooleanField(_('notify on assign'), default=True)
    notify_on_mention = models.BooleanField(_('notify on mention'), default=True)
    notify_on_comment = models.BooleanField(_('notify on comment'), default=True)
    notify_on_status_change = models.BooleanField(_('notify on status change'), default=False)
    notify_daily_summary = models.BooleanField(_('notify daily summary'), default=False)
    notify_weekly_digest = models.BooleanField(_('notify weekly digest'), default=True)

    class Meta:
        verbose_name = _('user profile')
        verbose_name_plural = _('user profiles')

    def __str__(self):
        return f'Profile: {self.user}'


class Organization(TimeStampedModel, UUIDModel, SoftDeleteModel, OwnedModel):
    """Organization/Workspace."""

    class Plan(models.TextChoices):
        FREE = 'free', _('Free')
        STARTER = 'starter', _('Starter')
        PROFESSIONAL = 'professional', _('Professional')
        ENTERPRISE = 'enterprise', _('Enterprise')

    name = models.CharField(_('name'), max_length=255)
    slug = models.SlugField(_('slug'), max_length=100, unique=True)
    description = models.TextField(_('description'), blank=True)
    logo = models.ImageField(_('logo'), upload_to='org_logos/', blank=True, null=True)

    # Owner
    owner = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        related_name='owned_organizations',
        verbose_name=_('owner'),
    )

    # Plan & billing
    plan = models.CharField(_('plan'), max_length=20, choices=Plan.choices, default=Plan.FREE)
    plan_expires_at = models.DateTimeField(_('plan expires at'), null=True, blank=True)
    max_members = models.PositiveIntegerField(_('max members'), default=10)
    max_projects = models.PositiveIntegerField(_('max projects'), default=5)
    max_storage_gb = models.PositiveIntegerField(_('max storage (GB)'), default=1)

    # Settings
    default_project_visibility = models.CharField(
        _('default project visibility'),
        max_length=20,
        choices=[('private', _('Private')), ('members', _('Organization Members')), ('public', _('Public'))],
        default='private',
    )
    require_2fa = models.BooleanField(_('require 2FA'), default=False)
    allow_sso = models.BooleanField(_('allow SSO'), default=False)
    sso_provider = models.CharField(_('SSO provider'), max_length=50, blank=True)

    # Domain verification
    verified_domain = models.CharField(_('verified domain'), max_length=255, blank=True)
    domain_verified_at = models.DateTimeField(_('domain verified at'), null=True, blank=True)

    is_active = models.BooleanField(_('active'), default=True)

    history = HistoricalRecords()

    class Meta:
        verbose_name = _('organization')
        verbose_name_plural = _('organizations')
        ordering = ['-created']
        indexes = [
            models.Index(fields=['slug']),
            models.Index(fields=['owner']),
            models.Index(fields=['is_active']),
        ]

    def __str__(self):
        return self.name

    @property
    def member_count(self):
        return self.memberships.filter(is_active=True).count()

    @property
    def project_count(self):
        return self.projects.filter(is_active=True).count()

    def can_add_member(self):
        return self.member_count < self.max_members

    def can_create_project(self):
        return self.project_count < self.max_projects


class Membership(TimeStampedModel, UUIDModel):
    """User membership in organization."""

    class Role(models.TextChoices):
        OWNER = 'owner', _('Owner')
        ADMIN = 'admin', _('Admin')
        MANAGER = 'manager', _('Manager')
        MEMBER = 'member', _('Member')
        VIEWER = 'viewer', _('Viewer')
        GUEST = 'guest', _('Guest')

    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='memberships',
    )
    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name='memberships',
    )
    role = models.CharField(_('role'), max_length=20, choices=Role.choices, default=Role.MEMBER)

    # Invitation
    invited_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='invitations_sent',
    )
    invited_at = models.DateTimeField(_('invited at'), auto_now_add=True)
    joined_at = models.DateTimeField(_('joined at'), null=True, blank=True)

    is_active = models.BooleanField(_('active'), default=True)

    class Meta:
        verbose_name = _('membership')
        verbose_name_plural = _('memberships')
        unique_together = [['user', 'organization']]
        ordering = ['-created']
        indexes = [
            models.Index(fields=['user', 'is_active']),
            models.Index(fields=['organization', 'is_active']),
        ]

    def __str__(self):
        return f'{self.user} - {self.organization} ({self.role})'

    def save(self, *args, **kwargs):
        if not self.joined_at and self.is_active:
            self.joined_at = timezone.now()
        super().save(*args, **kwargs)


class Team(TimeStampedModel, UUIDModel, SoftDeleteModel, OwnedModel):
    """Team within an organization."""

    name = models.CharField(_('name'), max_length=255)
    slug = models.SlugField(_('slug'), max_length=100)
    description = models.TextField(_('description'), blank=True)
    avatar = models.ImageField(_('avatar'), upload_to='team_avatars/', blank=True, null=True)

    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name='teams',
    )

    # Team leads
    leads = models.ManyToManyField(
        User,
        related_name='led_teams',
        blank=True,
    )

    # Members
    members = models.ManyToManyField(
        User,
        through='TeamMembership',
        related_name='teams',
        blank=True,
    )

    is_active = models.BooleanField(_('active'), default=True)

    class Meta:
        verbose_name = _('team')
        verbose_name_plural = _('teams')
        unique_together = [['slug', 'organization']]
        ordering = ['name']
        indexes = [
            models.Index(fields=['organization', 'is_active']),
        ]

    def __str__(self):
        return self.name


class TeamMembership(TimeStampedModel, UUIDModel):
    """User membership in team."""

    class Role(models.TextChoices):
        LEAD = 'lead', _('Lead')
        MEMBER = 'member', _('Member')

    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='team_memberships',
    )
    team = models.ForeignKey(
        Team,
        on_delete=models.CASCADE,
        related_name='team_memberships',
    )
    role = models.CharField(_('role'), max_length=20, choices=Role.choices, default=Role.MEMBER)

    is_active = models.BooleanField(_('active'), default=True)

    class Meta:
        verbose_name = _('team membership')
        verbose_name_plural = _('team memberships')
        unique_together = [['user', 'team']]
        ordering = ['-created']

    def __str__(self):
        return f'{self.user} - {self.team} ({self.role})'


class ProjectMembership(TimeStampedModel, UUIDModel):
    """User membership in project."""

    class Role(models.TextChoices):
        OWNER = 'owner', _('Owner')
        ADMIN = 'admin', _('Admin')
        MANAGER = 'manager', _('Manager')
        DEVELOPER = 'developer', _('Developer')
        DESIGNER = 'designer', _('Designer')
        QA = 'qa', _('QA/Tester')
        SCRUM_MASTER = 'scrum_master', _('Scrum Master')
        PRODUCT_OWNER = 'product_owner', _('Product Owner')
        VIEWER = 'viewer', _('Viewer')
        CLIENT = 'client', _('Client')

    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='project_memberships',
    )
    project = models.ForeignKey(
        'projects.Project',
        on_delete=models.CASCADE,
        related_name='project_memberships',
    )
    role = models.CharField(_('role'), max_length=20, choices=Role.choices, default=Role.DEVELOPER)

    # Permissions (granular)
    can_view = models.BooleanField(_('can view'), default=True)
    can_edit = models.BooleanField(_('can edit'), default=True)
    can_manage_tasks = models.BooleanField(_('can manage tasks'), default=False)
    can_manage_sprints = models.BooleanField(_('can manage sprints'), default=False)
    can_manage_members = models.BooleanField(_('can manage members'), default=False)
    can_manage_settings = models.BooleanField(_('can manage settings'), default=False)
    can_view_reports = models.BooleanField(_('can view reports'), default=True)
    can_manage_finance = models.BooleanField(_('can manage finance'), default=False)

    # Notification preferences for this project
    notify_on_assign = models.BooleanField(_('notify on assign'), default=True)
    notify_on_mention = models.BooleanField(_('notify on mention'), default=True)
    notify_on_comment = models.BooleanField(_('notify on comment'), default=True)
    notify_on_status_change = models.BooleanField(_('notify on status change'), default=False)

    is_active = models.BooleanField(_('active'), default=True)
    joined_at = models.DateTimeField(_('joined at'), auto_now_add=True)

    class Meta:
        verbose_name = _('project membership')
        verbose_name_plural = _('project memberships')
        unique_together = [['user', 'project']]
        ordering = ['-joined_at']
        indexes = [
            models.Index(fields=['project', 'is_active']),
            models.Index(fields=['user', 'is_active']),
        ]

    def __str__(self):
        return f'{self.user} - {self.project} ({self.role})'

    def save(self, *args, **kwargs):
        # Set permissions based on role
        if not self.pk:  # On creation
            self._set_default_permissions()
        super().save(*args, **kwargs)

    def _set_default_permissions(self):
        role_permissions = {
            self.Role.OWNER: {
                'can_view': True, 'can_edit': True, 'can_manage_tasks': True,
                'can_manage_sprints': True, 'can_manage_members': True,
                'can_manage_settings': True, 'can_view_reports': True, 'can_manage_finance': True,
            },
            self.Role.ADMIN: {
                'can_view': True, 'can_edit': True, 'can_manage_tasks': True,
                'can_manage_sprints': True, 'can_manage_members': True,
                'can_manage_settings': True, 'can_view_reports': True, 'can_manage_finance': True,
            },
            self.Role.MANAGER: {
                'can_view': True, 'can_edit': True, 'can_manage_tasks': True,
                'can_manage_sprints': True, 'can_manage_members': True,
                'can_manage_settings': False, 'can_view_reports': True, 'can_manage_finance': False,
            },
            self.Role.SCRUM_MASTER: {
                'can_view': True, 'can_edit': True, 'can_manage_tasks': True,
                'can_manage_sprints': True, 'can_manage_members': False,
                'can_manage_settings': False, 'can_view_reports': True, 'can_manage_finance': False,
            },
            self.Role.PRODUCT_OWNER: {
                'can_view': True, 'can_edit': True, 'can_manage_tasks': True,
                'can_manage_sprints': True, 'can_manage_members': False,
                'can_manage_settings': False, 'can_view_reports': True, 'can_manage_finance': False,
            },
            self.Role.DEVELOPER: {
                'can_view': True, 'can_edit': True, 'can_manage_tasks': False,
                'can_manage_sprints': False, 'can_manage_members': False,
                'can_manage_settings': False, 'can_view_reports': True, 'can_manage_finance': False,
            },
            self.Role.DESIGNER: {
                'can_view': True, 'can_edit': True, 'can_manage_tasks': False,
                'can_manage_sprints': False, 'can_manage_members': False,
                'can_manage_settings': False, 'can_view_reports': True, 'can_manage_finance': False,
            },
            self.Role.QA: {
                'can_view': True, 'can_edit': True, 'can_manage_tasks': False,
                'can_manage_sprints': False, 'can_manage_members': False,
                'can_manage_settings': False, 'can_view_reports': True, 'can_manage_finance': False,
            },
            self.Role.VIEWER: {
                'can_view': True, 'can_edit': False, 'can_manage_tasks': False,
                'can_manage_sprints': False, 'can_manage_members': False,
                'can_manage_settings': False, 'can_view_reports': True, 'can_manage_finance': False,
            },
            self.Role.CLIENT: {
                'can_view': True, 'can_edit': False, 'can_manage_tasks': False,
                'can_manage_sprints': False, 'can_manage_members': False,
                'can_manage_settings': False, 'can_view_reports': True, 'can_manage_finance': False,
            },
        }
        perms = role_permissions.get(self.role, role_permissions[self.Role.DEVELOPER])
        for key, value in perms.items():
            setattr(self, key, value)


class Invitation(TimeStampedModel, UUIDModel):
    """Invitation to join organization/project."""

    class Type(models.TextChoices):
        ORGANIZATION = 'organization', _('Organization')
        PROJECT = 'project', _('Project')
        TEAM = 'team', _('Team')

    email = models.EmailField(_('email'))
    type = models.CharField(_('type'), max_length=20, choices=Type.choices)
    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name='invitations',
    )
    project = models.ForeignKey(
        'projects.Project',
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='invitations',
    )
    team = models.ForeignKey(
        Team,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='invitations',
    )

    role = models.CharField(_('role'), max_length=20)
    invited_by = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='invitations_created',
    )

    token = models.UUIDField(_('token'), default=uuid.uuid4, unique=True, editable=False)
    expires_at = models.DateTimeField(_('expires at'))
    accepted_at = models.DateTimeField(_('accepted at'), null=True, blank=True)
    accepted_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='invitations_accepted',
    )

    class Meta:
        verbose_name = _('invitation')
        verbose_name_plural = _('invitations')
        ordering = ['-created']
        indexes = [
            models.Index(fields=['token']),
            models.Index(fields=['email', 'organization']),
        ]

    def __str__(self):
        return f'Invitation for {self.email} to {self.organization}'

    def is_expired(self):
        return timezone.now() > self.expires_at

    def is_valid(self):
        return not self.accepted_at and not self.is_expired()


class APIKey(TimeStampedModel, UUIDModel):
    """API keys for integrations."""

    name = models.CharField(_('name'), max_length=100)
    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name='api_keys',
    )
    created_by = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='api_keys_created',
    )

    key_hash = models.CharField(_('key hash'), max_length=64)  # SHA256
    key_prefix = models.CharField(_('key prefix'), max_length=8)  # First 8 chars for identification

    # Permissions
    scopes = models.JSONField(_('scopes'), default=list)  # e.g., ['projects:read', 'tasks:write']

    # Usage tracking
    last_used_at = models.DateTimeField(_('last used at'), null=True, blank=True)
    usage_count = models.PositiveIntegerField(_('usage count'), default=0)

    expires_at = models.DateTimeField(_('expires at'), null=True, blank=True)
    is_active = models.BooleanField(_('active'), default=True)

    class Meta:
        verbose_name = _('API key')
        verbose_name_plural = _('API keys')
        ordering = ['-created']
        indexes = [
            models.Index(fields=['organization', 'is_active']),
            models.Index(fields=['key_prefix']),
        ]

    def __str__(self):
        return f'{self.name} ({self.key_prefix}...)'


class AuditLog(TimeStampedModel, UUIDModel):
    """Audit log for important actions."""

    class Action(models.TextChoices):
        CREATE = 'create', _('Create')
        UPDATE = 'update', _('Update')
        DELETE = 'delete', _('Delete')
        LOGIN = 'login', _('Login')
        LOGOUT = 'logout', _('Logout')
        PERMISSION_CHANGE = 'permission_change', _('Permission Change')
        SETTINGS_CHANGE = 'settings_change', _('Settings Change')
        INVITE = 'invite', _('Invite')
        EXPORT = 'export', _('Export')
        IMPORT = 'import', _('Import')

    user = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='audit_logs',
    )
    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name='audit_logs',
    )
    project = models.ForeignKey(
        'projects.Project',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='audit_logs',
    )

    action = models.CharField(_('action'), max_length=30, choices=Action.choices)
    resource_type = models.CharField(_('resource type'), max_length=100)
    resource_id = models.UUIDField(_('resource ID'))
    resource_repr = models.CharField(_('resource representation'), max_length=255)

    changes = models.JSONField(_('changes'), default=dict, blank=True)
    ip_address = models.GenericIPAddressField(_('IP address'), null=True, blank=True)
    user_agent = models.TextField(_('user agent'), blank=True)

    class Meta:
        verbose_name = _('audit log')
        verbose_name_plural = _('audit logs')
        ordering = ['-created']
        indexes = [
            models.Index(fields=['organization', '-created']),
            models.Index(fields=['user', '-created']),
            models.Index(fields=['resource_type', 'resource_id']),
            models.Index(fields=['action']),
        ]

    def __str__(self):
        return f'{self.user} - {self.action} - {self.resource_type}#{self.resource_id}'