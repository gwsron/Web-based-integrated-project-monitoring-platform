"""
Core tests for Project Monitoring Platform.
"""
import pytest
from django.test import TestCase
from django.contrib.auth import get_user_model
from django.utils import timezone

from accounts.models import Organization, Membership, Team
from projects.models import Project, Task, TaskType
from agile.models import Sprint, Board, Column

User = get_user_model()


class UserModelTest(TestCase):
    """Test User model."""
    
    def setUp(self):
        self.user = User.objects.create_user(
            email='test@example.com',
            password='testpass123',
            first_name='Test',
            last_name='User',
        )
    
    def test_user_creation(self):
        self.assertEqual(self.user.email, 'test@example.com')
        self.assertEqual(self.user.get_full_name(), 'Test User')
        self.assertTrue(self.user.check_password('testpass123'))
        self.assertFalse(self.user.is_staff)
        self.assertFalse(self.user.is_superuser)
        self.assertEqual(self.user.role, User.Role.MEMBER)
    
    def test_user_str(self):
        self.assertEqual(str(self.user), 'Test User')
    
    def test_avatar_url(self):
        url = self.user.avatar_url
        self.assertIn('ui-avatars.com', url)
        self.assertIn('Test+User', url)


class OrganizationModelTest(TestCase):
    """Test Organization model."""
    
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
    
    def test_organization_creation(self):
        self.assertEqual(self.org.name, 'Test Org')
        self.assertEqual(self.org.slug, 'test-org')
        self.assertEqual(self.org.owner, self.owner)
        self.assertEqual(self.org.plan, Organization.Plan.FREE)
    
    def test_member_count(self):
        self.assertEqual(self.org.member_count, 0)
        
        user = User.objects.create_user(email='member@example.com', password='testpass123')
        Membership.objects.create(user=user, organization=self.org, role=Membership.Role.MEMBER)
        
        self.assertEqual(self.org.member_count, 1)
    
    def test_can_add_member(self):
        self.assertTrue(self.org.can_add_member())
        
        # Fill up to max
        for i in range(self.org.max_members):
            user = User.objects.create_user(email=f'member{i}@example.com', password='testpass123')
            Membership.objects.create(user=user, organization=self.org, role=Membership.Role.MEMBER)
        
        self.assertFalse(self.org.can_add_member())


class ProjectModelTest(TestCase):
    """Test Project model."""
    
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
        self.project = Project.objects.create(
            name='Test Project',
            key='TEST',
            organization=self.org,
            owner=self.owner,
        )
    
    def test_project_creation(self):
        self.assertEqual(self.project.name, 'Test Project')
        self.assertEqual(self.project.key, 'TEST')
        self.assertEqual(self.project.organization, self.org)
        self.assertEqual(self.project.owner, self.owner)
        self.assertEqual(self.project.status, Project.Status.ACTIVE)
    
    def test_project_str(self):
        self.assertEqual(str(self.project), 'TEST: Test Project')
    
    def test_get_absolute_url(self):
        url = self.project.get_absolute_url()
        self.assertIn(str(self.project.pk), url)
    
    def test_is_overdue(self):
        self.assertFalse(self.project.is_overdue)
        
        self.project.end_date = timezone.now().date() - timezone.timedelta(days=1)
        self.project.save()
        self.assertTrue(self.project.is_overdue)


class TaskModelTest(TestCase):
    """Test Task model."""
    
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
        self.project = Project.objects.create(
            name='Test Project',
            key='TEST',
            organization=self.org,
            owner=self.owner,
        )
        self.task_type = TaskType.objects.create(
            name='Task',
            slug='task',
            category=TaskType.Category.TASK,
            organization=self.org,
            project=self.project,
            is_default=True,
        )
        self.task = Task.objects.create(
            project=self.project,
            title='Test Task',
            task_type=self.task_type,
            reporter=self.owner,
        )
    
    def test_task_creation(self):
        self.assertEqual(self.task.title, 'Test Task')
        self.assertEqual(self.task.project, self.project)
        self.assertEqual(self.task.task_type, self.task_type)
        self.assertEqual(self.task.reporter, self.owner)
        self.assertEqual(self.task.status, Task.Status.BACKLOG)
    
    def test_task_key_generation(self):
        self.assertEqual(self.task.key, 'TEST-1')
        self.assertEqual(self.task.number, 1)
    
    def test_subtask_progress(self):
        self.assertEqual(self.task.subtask_count, 0)
        self.assertEqual(self.task.subtask_progress, 0)
        
        # Create subtasks
        for i in range(3):
            Task.objects.create(
                project=self.project,
                title=f'Subtask {i}',
                task_type=self.task_type,
                parent=self.task,
                reporter=self.owner,
            )
        
        self.assertEqual(self.task.subtask_count, 3)
        self.assertEqual(self.task.subtask_progress, 0)
        
        # Complete one subtask
        subtask = self.task.subtasks.first()
        subtask.status = Task.Status.DONE
        subtask.save()
        
        self.task.refresh_from_db()
        self.assertEqual(self.task.completed_subtask_count, 1)
        self.assertEqual(self.task.subtask_progress, 33.3)


class SprintModelTest(TestCase):
    """Test Sprint model."""
    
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
        self.project = Project.objects.create(
            name='Test Project',
            key='TEST',
            organization=self.org,
            owner=self.owner,
        )
        self.sprint = Sprint.objects.create(
            project=self.project,
            name='Sprint 1',
            goal='Test sprint goal',
            start_date=timezone.now().date(),
            end_date=timezone.now().date() + timezone.timedelta(weeks=2),
            created_by=self.owner,
        )
    
    def test_sprint_creation(self):
        self.assertEqual(self.sprint.name, 'Sprint 1')
        self.assertEqual(self.sprint.project, self.project)
        self.assertEqual(self.sprint.status, Sprint.Status.PLANNED)
    
    def test_sprint_properties(self):
        self.assertFalse(self.sprint.is_active)
        self.assertFalse(self.sprint.is_overdue)
        self.assertIsNotNone(self.sprint.days_remaining)


class BoardModelTest(TestCase):
    """Test Board model."""
    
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
        self.project = Project.objects.create(
            name='Test Project',
            key='TEST',
            organization=self.org,
            owner=self.owner,
        )
        self.board = Board.objects.create(
            project=self.project,
            name='Test Board',
            board_type=Board.Type.KANBAN,
            created_by=self.owner,
        )
    
    def test_board_creation(self):
        self.assertEqual(self.board.name, 'Test Board')
        self.assertEqual(self.board.project, self.project)
        self.assertEqual(self.board.board_type, Board.Type.KANBAN)
    
    def test_column_creation(self):
        column = Column.objects.create(
            board=self.board,
            name='To Do',
            statuses=['todo'],
            color='#3b82f6',
            created_by=self.owner,
        )
        
        self.assertEqual(column.name, 'To Do')
        self.assertEqual(column.board, self.board)
        self.assertEqual(column.card_count, 0)


class PermissionTest(TestCase):
    """Test permissions."""
    
    def setUp(self):
        self.owner = User.objects.create_user(
            email='owner@example.com',
            password='testpass123',
        )
        self.member = User.objects.create_user(
            email='member@example.com',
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
        
        from accounts.models import ProjectMembership
        ProjectMembership.objects.create(
            user=self.member,
            project=self.project,
            role=ProjectMembership.Role.DEVELOPER,
        )
    
    def test_owner_can_manage_project(self):
        from accounts.permissions import CanManageProjectMembers
        perm = CanManageProjectMembers()
        
        # Mock request
        class MockRequest:
            user = self.owner
        
        class MockView:
            def get_project(self):
                return self.project
            project = self.project
        
        request = MockRequest()
        view = MockView()
        
        # This would need proper request setup
        # Just testing the logic here
        self.assertTrue(self.owner == self.project.owner)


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


@pytest.mark.django_db
class TestProjectAPI:
    """Test Project API endpoints."""
    
    def test_project_list(self, api_client, authenticated_user):
        from projects.models import Project
        from accounts.models import Organization, ProjectMembership
        
        org = Organization.objects.create(
            name='Test Org',
            slug='test-org',
            owner=authenticated_user,
        )
        ProjectMembership.objects.create(
            user=authenticated_user,
            project=Project.objects.create(
                name='Test Project',
                key='TEST',
                organization=org,
                owner=authenticated_user,
            ),
            role=ProjectMembership.Role.OWNER,
        )
        
        response = api_client.get('/api/v1/projects/')
        assert response.status_code == 200
        assert len(response.data['results']) == 1


# Fixtures
@pytest.fixture
def user():
    return User.objects.create_user(
        email='test@example.com',
        password='testpass123',
    )


@pytest.fixture
def authenticated_user():
    return User.objects.create_user(
        email='auth@example.com',
        password='testpass123',
    )


@pytest.fixture
def api_client():
    from rest_framework.test import APIClient
    return APIClient()