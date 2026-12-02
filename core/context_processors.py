"""
Context processors for Project Monitoring Platform.
"""
from django.conf import settings
from django.urls import reverse, NoReverseMatch


def organization_context(request):
    """Add organization context to all templates."""
    context = {
        'current_organization': getattr(request, 'organization', None),
        'user_organizations': [],
    }

    if request.user.is_authenticated:
        context['user_organizations'] = request.user.organizations.filter(is_active=True)[:10]

    return context


def project_context(request):
    """Add project context to all templates."""
    context = {
        'current_project': getattr(request, 'project', None),
        'recent_projects': [],
    }

    if request.user.is_authenticated and request.organization:
        from projects.models import Project
        context['recent_projects'] = Project.objects.filter(
            organization=request.organization,
            members=request.user,
        ).select_related('owner').order_by('-updated_at')[:5]

    return context


def settings_context(request):
    """Add selected settings to templates."""
    return {
        'DEBUG': settings.DEBUG,
        'SITE_NAME': getattr(settings, 'SITE_NAME', 'Project Monitor'),
        'SITE_URL': getattr(settings, 'SITE_URL', '/'),
        'FEATURES': settings.FEATURES,
        'VERSION': getattr(settings, 'VERSION', '1.0.0'),
    }


def navigation_context(request):
    """Build navigation menu based on permissions."""
    nav_items = []

    if request.user.is_authenticated:
        # Main navigation
        nav_items = [
            {
                'label': 'Dashboard',
                'url': reverse('dashboard:home'),
                'icon': 'home',
                'active': request.resolver_match and request.resolver_match.namespace == 'dashboard',
            },
            {
                'label': 'Projects',
                'url': reverse('projects:list'),
                'icon': 'folder',
                'active': request.resolver_match and request.resolver_match.namespace == 'projects',
                'children': [
                    {'label': 'All Projects', 'url': reverse('projects:list')},
                    {'label': 'My Projects', 'url': reverse('projects:my_projects')},
                    {'label': 'Templates', 'url': reverse('projects:templates')},
                ] if request.user.has_perm('projects.view_project') else [],
            },
        ]

        # Agile navigation
        if request.project:
            nav_items.extend([
                {
                    'label': 'Backlog',
                    'url': reverse('agile:backlog', kwargs={'project_pk': request.project.pk}),
                    'icon': 'list',
                    'active': request.resolver_match and 'backlog' in request.resolver_match.url_name,
                },
                {
                    'label': 'Sprints',
                    'url': reverse('agile:sprint_list', kwargs={'project_pk': request.project.pk}),
                    'icon': 'calendar',
                    'active': request.resolver_match and 'sprint' in request.resolver_match.url_name,
                },
                {
                    'label': 'Board',
                    'url': reverse('agile:board', kwargs={'project_pk': request.project.pk}),
                    'icon': 'kanban',
                    'active': request.resolver_match and 'board' in request.resolver_match.url_name,
                },
                {
                    'label': 'Roadmap',
                    'url': reverse('agile:roadmap', kwargs={'project_pk': request.project.pk}),
                    'icon': 'map',
                    'active': request.resolver_match and 'roadmap' in request.resolver_match.url_name,
                },
            ])

        # Resources & Finance
        if request.user.has_perm('resources.view_allocation') or request.user.has_perm('finance.view_budget'):
            nav_items.append({
                'label': 'Resources',
                'url': '#',
                'icon': 'users',
                'children': [
                    {'label': 'Capacity', 'url': reverse('resources:capacity')},
                    {'label': 'Allocations', 'url': reverse('resources:allocations')},
                    {'label': 'Timesheets', 'url': reverse('resources:timesheets')},
                ] if request.user.has_perm('resources.view_allocation') else [],
            })

            nav_items.append({
                'label': 'Finance',
                'url': '#',
                'icon': 'dollar-sign',
                'children': [
                    {'label': 'Budgets', 'url': reverse('finance:budget_list')},
                    {'label': 'Expenses', 'url': reverse('finance:expense_list')},
                    {'label': 'Reports', 'url': reverse('finance:reports')},
                ] if request.user.has_perm('finance.view_budget') else [],
            })

        # Documents & Risks
        nav_items.extend([
            {
                'label': 'Documents',
                'url': reverse('documents:library'),
                'icon': 'file-text',
                'active': request.resolver_match and request.resolver_match.namespace == 'documents',
            },
            {
                'label': 'Risks & Issues',
                'url': reverse('risks:register'),
                'icon': 'alert-triangle',
                'active': request.resolver_match and request.resolver_match.namespace == 'risks',
            },
        ])

        # Admin/Reports
        if request.user.is_staff or request.user.has_perm('dashboards.view_report'):
            nav_items.append({
                'label': 'Reports',
                'url': reverse('dashboards:reports'),
                'icon': 'bar-chart',
                'active': request.resolver_match and request.resolver_match.namespace == 'dashboards',
            })

        if request.user.is_superuser:
            nav_items.append({
                'label': 'Admin',
                'url': reverse('admin:index'),
                'icon': 'settings',
                'external': True,
            })

    return {'navigation': nav_items}


def notification_context(request):
    """Add notification counts to context."""
    if request.user.is_authenticated:
        from notifications.models import Notification
        unread_count = Notification.objects.filter(
            recipient=request.user,
            unread=True
        ).count()
        return {'notification_unread_count': unread_count}
    return {'notification_unread_count': 0}