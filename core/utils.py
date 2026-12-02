"""
Utility functions for Project Monitoring Platform.
"""
import uuid
import hashlib
import secrets
import string
from datetime import timedelta
from django.utils import timezone
from django.utils.text import slugify
from django.conf import settings
from django.core.cache import cache


def generate_unique_code(prefix='', length=8, model=None, field='code'):
    """
    Generate a unique code with prefix.
    If model and field provided, checks for uniqueness in database.
    """
    chars = string.ascii_uppercase + string.digits
    max_attempts = 10

    for _ in range(max_attempts):
        code = prefix + ''.join(secrets.choice(chars) for _ in range(length))
        if model:
            if not model.objects.filter(**{field: code}).exists():
                return code
        else:
            return code

    # Fallback with timestamp
    return prefix + timezone.now().strftime('%Y%m%d%H%M%S')[-length:]


def generate_slug(base_string, model=None, field='slug', max_length=255):
    """Generate a unique slug."""
    base_slug = slugify(base_string)[:max_length]
    if not base_slug:
        base_slug = 'item'

    if not model:
        return base_slug

    slug = base_slug
    counter = 1
    while model.objects.filter(**{field: slug}).exists():
        suffix = f'-{counter}'
        slug = base_slug[:max_length - len(suffix)] + suffix
        counter += 1

    return slug


def get_current_organization(request):
    """Get current organization from request."""
    return getattr(request, 'organization', None)


def get_current_project(request):
    """Get current project from request."""
    return getattr(request, 'project', None)


def set_current_organization(request, organization):
    """Set current organization in session."""
    if organization:
        request.session['current_organization_id'] = str(organization.id)
        request.organization = organization
    else:
        request.session.pop('current_organization_id', None)
        request.organization = None


def set_current_project(request, project):
    """Set current project in session."""
    if project:
        request.session['current_project_id'] = str(project.id)
        request.project = project
    else:
        request.session.pop('current_project_id', None)
        request.project = None


def get_client_ip(request):
    """Get client IP address from request."""
    x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
    if x_forwarded_for:
        ip = x_forwarded_for.split(',')[0].strip()
    else:
        ip = request.META.get('REMOTE_ADDR')
    return ip


def get_user_agent(request):
    """Get user agent from request."""
    return request.META.get('HTTP_USER_AGENT', '')


def cache_key(*parts, prefix='pm'):
    """Generate a cache key."""
    return f'{prefix}:{":".join(str(p) for p in parts)}'


def invalidate_cache_pattern(pattern):
    """Invalidate cache keys matching pattern."""
    # This requires django-redis with KEYS support
    from django_redis import get_redis_connection
    redis = get_redis_connection('default')
    keys = redis.keys(f'pm:{pattern}*')
    if keys:
        redis.delete(*keys)


def calculate_progress(completed, total):
    """Calculate progress percentage."""
    if total == 0:
        return 0
    return round((completed / total) * 100, 1)


def format_timedelta(td):
    """Format timedelta as human readable string."""
    if not td:
        return ''

    total_seconds = int(td.total_seconds())
    if total_seconds < 0:
        return 'Overdue'

    days = total_seconds // 86400
    hours = (total_seconds % 86400) // 3600
    minutes = (total_seconds % 3600) // 60

    parts = []
    if days:
        parts.append(f'{days}d')
    if hours:
        parts.append(f'{hours}h')
    if minutes or not parts:
        parts.append(f'{minutes}m')

    return ' '.join(parts)


def parse_duration(duration_str):
    """Parse duration string (e.g., '2d 4h 30m') to timedelta."""
    if not duration_str:
        return timedelta()

    total_seconds = 0
    parts = duration_str.split()

    for part in parts:
        part = part.strip().lower()
        if part.endswith('d'):
            total_seconds += int(part[:-1]) * 86400
        elif part.endswith('h'):
            total_seconds += int(part[:-1]) * 3600
        elif part.endswith('m'):
            total_seconds += int(part[:-1]) * 60
        elif part.endswith('s'):
            total_seconds += int(part[:-1])

    return timedelta(seconds=total_seconds)


def get_file_hash(file_obj, algorithm='sha256'):
    """Calculate hash of file."""
    hash_func = hashlib.new(algorithm)
    for chunk in file_obj.chunks():
        hash_func.update(chunk)
    return hash_func.hexdigest()


def sanitize_filename(filename):
    """Sanitize filename for safe storage."""
    # Remove path components
    filename = filename.split('/')[-1].split('\\')[-1]
    # Remove special characters
    allowed = set(string.ascii_letters + string.digits + '._- ')
    filename = ''.join(c for c in filename if c in allowed)
    # Limit length
    return filename[:255]


def build_absolute_uri(request, path):
    """Build absolute URI from request."""
    return request.build_absolute_uri(path)


def get_model_fields(model, exclude=None):
    """Get editable fields for a model."""
    exclude = exclude or []
    fields = []
    for field in model._meta.get_fields():
        if field.editable and not field.auto_created and field.name not in exclude:
            fields.append(field.name)
    return fields


def model_to_dict(instance, fields=None, exclude=None):
    """Convert model instance to dict."""
    from django.forms.models import model_to_dict as django_model_to_dict
    return django_model_to_dict(instance, fields=fields, exclude=exclude)


def chunk_queryset(queryset, chunk_size=1000):
    """Iterate over queryset in chunks."""
    pk = 0
    last_pk = queryset.order_by('-pk').values_list('pk', flat=True).first()
    if last_pk is None:
        return

    queryset = queryset.order_by('pk')
    while pk < last_pk:
        chunk = queryset.filter(pk__gt=pk)[:chunk_size]
        chunk_list = list(chunk)
        if not chunk_list:
            break
        yield chunk_list
        pk = chunk_list[-1].pk


def send_notification(recipient, verb, actor=None, target=None, action_object=None, **kwargs):
    """Send a notification using actstream."""
    from actstream import action
    action.send(actor, verb=verb, target=target, action_object=action_object, **kwargs)


def get_organization_members(organization, role=None):
    """Get members of an organization."""
    from accounts.models import Membership
    qs = Membership.objects.filter(organization=organization, is_active=True).select_related('user')
    if role:
        qs = qs.filter(role=role)
    return qs


def get_project_members(project, role=None):
    """Get members of a project."""
    from accounts.models import ProjectMembership
    qs = ProjectMembership.objects.filter(project=project, is_active=True).select_related('user')
    if role:
        qs = qs.filter(role=role)
    return qs


def user_can_access_project(user, project, permission=None):
    """Check if user can access project."""
    if user.is_superuser:
        return True

    if project.organization not in user.organizations.all():
        return False

    if permission:
        from guardian.shortcuts import get_objects_for_user
        return project in get_objects_for_user(user, permission, project.organization)

    # Check project membership
    from accounts.models import ProjectMembership
    return ProjectMembership.objects.filter(
        project=project,
        user=user,
        is_active=True
    ).exists()


def get_user_projects(user, organization=None, permission=None):
    """Get projects user has access to."""
    from projects.models import Project
    from accounts.models import ProjectMembership

    qs = Project.objects.filter(members=user, is_active=True)

    if organization:
        qs = qs.filter(organization=organization)

    if permission:
        from guardian.shortcuts import get_objects_for_user
        qs = get_objects_for_user(user, permission, qs)

    return qs.distinct()


def get_next_order(model, filters=None):
    """Get next order value for ordered model."""
    qs = model.objects.all()
    if filters:
        qs = qs.filter(**filters)
    max_order = qs.aggregate(max_order=models.Max('order'))['max_order']
    return (max_order or 0) + 1


# Import models at bottom to avoid circular imports
from django.db import models