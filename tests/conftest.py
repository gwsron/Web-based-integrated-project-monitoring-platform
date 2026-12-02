"""
Pytest configuration and fixtures for Project Monitoring Platform.
"""
import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

User = get_user_model()


@pytest.fixture
def user(db):
    """Create a regular user."""
    return User.objects.create_user(
        email='test@example.com',
        password='testpass123',
        first_name='Test',
        last_name='User',
    )


@pytest.fixture
def admin_user(db):
    """Create an admin user."""
    return User.objects.create_superuser(
        email='admin@example.com',
        password='adminpass123',
        first_name='Admin',
        last_name='User',
    )


@pytest.fixture
def organization(db, admin_user):
    """Create an organization."""
    from accounts.models import Organization
    return Organization.objects.create(
        name='Test Organization',
        slug='test-org',
        owner=admin_user,
    )


@pytest.fixture
def membership(db, user, organization):
    """Create a membership."""
    from accounts.models import Membership
    return Membership.objects.create(
        user=user,
        organization=organization,
        role=Membership.Role.MEMBER,
    )


@pytest.fixture
def project(db, admin_user, organization):
    """Create a project."""
    from projects.models import Project
    return Project.objects.create(
        name='Test Project',
        key='TEST',
        organization=organization,
        owner=admin_user,
    )


@pytest.fixture
def project_membership(db, user, project):
    """Create a project membership."""
    from accounts.models import ProjectMembership
    return ProjectMembership.objects.create(
        user=user,
        project=project,
        role=ProjectMembership.Role.DEVELOPER,
    )


@pytest.fixture
def task_type(db, project):
    """Create a task type."""
    from projects.models import TaskType
    return TaskType.objects.create(
        name='Task',
        slug='task',
        category='task',
        organization=project.organization,
        project=project,
        is_default=True,
    )


@pytest.fixture
def task(db, project, task_type, admin_user):
    """Create a task."""
    from projects.models import Task
    return Task.objects.create(
        project=project,
        title='Test Task',
        task_type=task_type,
        reporter=admin_user,
    )


@pytest.fixture
def sprint(db, project, admin_user):
    """Create a sprint."""
    from agile.models import Sprint
    from django.utils import timezone
    return Sprint.objects.create(
        project=project,
        name='Sprint 1',
        goal='Test sprint',
        start_date=timezone.now().date(),
        end_date=timezone.now().date() + timezone.timedelta(weeks=2),
        created_by=admin_user,
    )


@pytest.fixture
def board(db, project, admin_user):
    """Create a board."""
    from agile.models import Board
    return Board.objects.create(
        project=project,
        name='Test Board',
        board_type='kanban',
        created_by=admin_user,
    )


@pytest.fixture
def api_client():
    """Return an API client."""
    return APIClient()


@pytest.fixture
def authenticated_client(api_client, user):
    """Return an authenticated API client."""
    api_client.force_authenticate(user=user)
    return api_client


@pytest.fixture
def admin_client(api_client, admin_user):
    """Return an admin authenticated API client."""
    api_client.force_authenticate(user=admin_user)
    return api_client


@pytest.fixture
def jwt_token(user):
    """Return a JWT token for a user."""
    refresh = RefreshToken.for_user(user)
    return {
        'access': str(refresh.access_token),
        'refresh': str(refresh),
    }


@pytest.fixture
def jwt_client(api_client, jwt_token):
    """Return an API client with JWT authentication."""
    api_client.credentials(HTTP_AUTHORIZATION=f'Bearer {jwt_token["access"]}')
    return api_client


# Celery fixtures
@pytest.fixture(autouse=True)
def celery_eager(settings):
    """Run Celery tasks eagerly in tests."""
    settings.CELERY_TASK_ALWAYS_EAGER = True
    settings.CELERY_TASK_EAGER_PROPAGATES = True


# Settings fixtures
@pytest.fixture
def settings_debug(settings):
    """Enable debug mode for tests."""
    settings.DEBUG = True
    return settings


# Mock fixtures
@pytest.fixture
def mock_request(user):
    """Create a mock request object."""
    from django.test import RequestFactory
    factory = RequestFactory()
    request = factory.get('/')
    request.user = user
    request.session = {}
    return request


@pytest.fixture
def mock_organization(admin_user):
    """Create a mock organization."""
    from accounts.models import Organization
    return Organization.objects.create(
        name='Mock Org',
        slug='mock-org',
        owner=admin_user,
    )