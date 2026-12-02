"""
Tests for Accounts models.
"""
import pytest
from django.test import TestCase
from django.contrib.auth import get_user_model
from django.utils import timezone

from accounts.models import User, Organization, Membership, Team, TeamMembership, ProjectMembership, Invitation

User = get_user_model()


class UserModelTest(TestCase):
    """Test User model."""
    
    def test_create_user(self):
        user = User.objects.create_user(
            email='test@example.com',
            password='testpass123',
            first_name='Test',
            last_name='User',
        )
        self.assertEqual(user.email, 'test@example.com')
        self.assertTrue(user.check_password('testpass123'))
        self.assertEqual(user.get_full_name(), 'Test User')
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)
    
    def test_create_superuser(self):
        user = User.objects.create_superuser(
            email='admin@example.com',
            password='adminpass123',
        )
        self.assertTrue(user.is_staff)
        self.assertTrue(user.is_superuser)
        self.assertEqual(user.role, User.Role.ADMIN)
    
    def test_email_normalization(self):
        user = User.objects.create_user(
            email='TEST@EXAMPLE.COM',
            password='testpass123',
        )
        self.assertEqual(user.email, 'test@example.com')


class OrganizationModelTest(TestCase):
    """Test Organization model."""
    
    def setUp(self):
        self.owner = User.objects.create_user(
            email='owner@example.com',
            password='testpass123',
        )
    
    def test_create_organization(self):
        org = Organization.objects.create(
            name='Test Org',
            slug='test-org',
            owner=self.owner,
        )
        self.assertEqual(org.name, 'Test Org')
        self.assertEqual(org.slug, 'test-org')
        self.assertEqual(org.owner, self.owner)
        self.assertEqual(org.plan, Organization.Plan.FREE)
        self.assertTrue(org.is_active)
    
    def test_member_count(self):
        org = Organization.objects.create(
            name='Test Org',
            slug='test-org',
            owner=self.owner,
        )
        self.assertEqual(org.member_count, 0)
        
        user = User.objects.create_user(email='member@example.com', password='testpass123')
        Membership.objects.create(user=user, organization=org, role=Membership.Role.MEMBER)
        
        self.assertEqual(org.member_count, 1)
    
    def test_can_add_member(self):
        org = Organization.objects.create(
            name='Test Org',
            slug='test-org',
            owner=self.owner,
            max_members=2,
        )
        self.assertTrue(org.can_add_member())
        
        user1 = User.objects.create_user(email='member1@example.com', password='testpass123')
        Membership.objects.create(user=user1, organization=org, role=Membership.Role.MEMBER)
        self.assertTrue(org.can_add_member())
        
        user2 = User.objects.create_user(email='member2@example.com', password='testpass123')
        Membership.objects.create(user=user2, organization=org, role=Membership.Role.MEMBER)
        self.assertFalse(org.can_add_member())


class MembershipModelTest(TestCase):
    """Test Membership model."""
    
    def setUp(self):
        self.owner = User.objects.create_user(
            email='owner@example.com',
            password='testpass123',
        )
        self.org = Organization.objects.create(
            name='Test Org',
            slug='test-org',
            owner=self.owner,
        )
    
    def test_create_membership(self):
        user = User.objects.create_user(email='member@example.com', password='testpass123')
        membership = Membership.objects.create(
            user=user,
            organization=self.org,
            role=Membership.Role.MEMBER,
        )
        self.assertEqual(membership.user, user)
        self.assertEqual(membership.organization, self.org)
        self.assertEqual(membership.role, Membership.Role.MEMBER)
        self.assertTrue(membership.is_active)
    
    def test_join_date_set_on_activation(self):
        user = User.objects.create_user(email='member@example.com', password='testpass123')
        membership = Membership.objects.create(
            user=user,
            organization=self.org,
            role=Membership.Role.MEMBER,
            is_active=False,
        )
        self.assertIsNone(membership.joined_at)
        
        membership.is_active = True
        membership.save()
        self.assertIsNotNone(membership.joined_at)


class TeamModelTest(TestCase):
    """Test Team model."""
    
    def setUp(self):
        self.owner = User.objects.create_user(
            email='owner@example.com',
            password='testpass123',
        )
        self.org = Organization.objects.create(
            name='Test Org',
            slug='test-org',
            owner=self.owner,
        )
    
    def test_create_team(self):
        team = Team.objects.create(
            name='Engineering',
            slug='engineering',
            organization=self.org,
            created_by=self.owner,
        )
        self.assertEqual(team.name, 'Engineering')
        self.assertEqual(team.organization, self.org)
        self.assertTrue(team.is_active)
    
    def test_team_membership(self):
        team = Team.objects.create(
            name='Engineering',
            slug='engineering',
            organization=self.org,
            created_by=self.owner,
        )
        user = User.objects.create_user(email='member@example.com', password='testpass123')
        
        membership = TeamMembership.objects.create(
            user=user,
            team=team,
            role=TeamMembership.Role.MEMBER,
        )
        self.assertEqual(membership.user, user)
        self.assertEqual(membership.team, team)
        self.assertEqual(membership.role, TeamMembership.Role.MEMBER)


class ProjectMembershipModelTest(TestCase):
    """Test ProjectMembership model."""
    
    def setUp(self):
        from projects.models import Project
        self.owner = User.objects.create_user(
            email='owner@example.com',
            password='testpass123',
        )
        self.org = Organization.objects.create(
            name='Test Org',
            slug='test-org',
            owner=self.owner,
        )
        self.project = Project.objects.create(
            name='Test Project',
            key='TEST',
            organization=self.org,
            owner=self.owner,
        )
    
    def test_create_project_membership(self):
        user = User.objects.create_user(email='member@example.com', password='testpass123')
        membership = ProjectMembership.objects.create(
            user=user,
            project=self.project,
            role=ProjectMembership.Role.DEVELOPER,
        )
        self.assertEqual(membership.user, user)
        self.assertEqual(membership.project, self.project)
        self.assertEqual(membership.role, ProjectMembership.Role.DEVELOPER)
        self.assertTrue(membership.can_view)
        self.assertTrue(membership.can_edit)
        self.assertFalse(membership.can_manage_tasks)
    
    def test_permissions_by_role(self):
        user = User.objects.create_user(email='member@example.com', password='testpass123')
        
        # Test owner permissions
        membership = ProjectMembership.objects.create(
            user=user,
            project=self.project,
            role=ProjectMembership.Role.OWNER,
        )
        self.assertTrue(membership.can_manage_tasks)
        self.assertTrue(membership.can_manage_members)
        self.assertTrue(membership.can_manage_settings)
        self.assertTrue(membership.can_manage_finance)
        
        # Test viewer permissions
        user2 = User.objects.create_user(email='viewer@example.com', password='testpass123')
        membership2 = ProjectMembership.objects.create(
            user=user2,
            project=self.project,
            role=ProjectMembership.Role.VIEWER,
        )
        self.assertTrue(membership2.can_view)
        self.assertFalse(membership2.can_edit)
        self.assertFalse(membership2.can_manage_tasks)


class InvitationModelTest(TestCase):
    """Test Invitation model."""
    
    def setUp(self):
        self.owner = User.objects.create_user(
            email='owner@example.com',
            password='testpass123',
        )
        self.org = Organization.objects.create(
            name='Test Org',
            slug='test-org',
            owner=self.owner,
        )
    
    def test_create_invitation(self):
        invitation = Invitation.objects.create(
            email='new@example.com',
            type=Invitation.Type.ORGANIZATION,
            organization=self.org,
            role=Membership.Role.MEMBER,
            invited_by=self.owner,
        )
        self.assertEqual(invitation.email, 'new@example.com')
        self.assertEqual(invitation.organization, self.org)
        self.assertIsNotNone(invitation.token)
        self.assertIsNone(invitation.accepted_at)
    
    def test_is_expired(self):
        invitation = Invitation.objects.create(
            email='new@example.com',
            type=Invitation.Type.ORGANIZATION,
            organization=self.org,
            role=Membership.Role.MEMBER,
            invited_by=self.owner,
            expires_at=timezone.now() - timezone.timedelta(days=1),
        )
        self.assertTrue(invitation.is_expired())
        self.assertFalse(invitation.is_valid())
    
    def test_is_valid(self):
        invitation = Invitation.objects.create(
            email='new@example.com',
            type=Invitation.Type.ORGANIZATION,
            organization=self.org,
            role=Membership.Role.MEMBER,
            invited_by=self.owner,
            expires_at=timezone.now() + timezone.timedelta(days=7),
        )
        self.assertTrue(invitation.is_valid())
        self.assertFalse(invitation.is_expired())


# Pytest-style tests
@pytest.mark.django_db
class TestUserAPI:
    """Test User API endpoints."""
    
    def test_user_creation(self, api_client):
        from accounts.models import User
        user = User.objects.create_user(
            email='api@example.com',
            password='testpass123',
        )
        assert user.email == 'api@example.com'
        assert user.check_password('testpass123')
    
    def test_user_list(self, authenticated_client, user):
        response = authenticated_client.get('/api/v1/users/')
        assert response.status_code == 200
        assert len(response.data['results']) >= 1


@pytest.mark.django_db
class TestOrganizationAPI:
    """Test Organization API endpoints."""
    
    def test_organization_creation(self, authenticated_client, admin_user):
        response = authenticated_client.post('/api/v1/organizations/', {
            'name': 'New Org',
            'slug': 'new-org',
        })
        assert response.status_code == 201
        assert response.data['name'] == 'New Org'
        assert response.data['slug'] == 'new-org'
    
    def test_organization_list(self, authenticated_client, admin_user):
        from accounts.models import Organization
        org = Organization.objects.create(
            name='Test Org',
            slug='test-org',
            owner=admin_user,
        )
        response = authenticated_client.get('/api/v1/organizations/')
        assert response.status_code == 200
        assert len(response.data['results']) >= 1


# Fixtures
@pytest.fixture
def user(db):
    return User.objects.create_user(
        email='test@example.com',
        password='testpass123',
    )


@pytest.fixture
def admin_user(db):
    return User.objects.create_superuser(
        email='admin@example.com',
        password='adminpass123',
    )


@pytest.fixture
def api_client():
    from rest_framework.test import APIClient
    return APIClient()


@pytest.fixture
def authenticated_client(api_client, user):
    api_client.force_authenticate(user=user)
    return api_client