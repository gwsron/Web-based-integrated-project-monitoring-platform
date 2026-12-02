"""
Core views for Project Monitoring Platform.
"""
from django.shortcuts import render, redirect
from django.views.generic import TemplateView, View
from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import JsonResponse, HttpResponse
from django.conf import settings
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.utils.decorators import method_decorator

import structlog

logger = structlog.get_logger(__name__)


class HomeView(TemplateView):
    """Landing page."""
    template_name = 'core/home.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update({
            'site_name': getattr(settings, 'SITE_NAME', 'Project Monitor'),
            'features': settings.FEATURES,
        })
        return context


class DashboardView(LoginRequiredMixin, TemplateView):
    """Main dashboard view."""
    template_name = 'core/dashboard.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user

        # Get user's organizations
        organizations = user.organizations.filter(is_active=True)

        # Get recent projects
        from projects.models import Project
        recent_projects = Project.objects.filter(
            organization__in=organizations,
            members=user,
            is_active=True,
        ).select_related('organization', 'owner').order_by('-updated_at')[:10]

        # Get assigned tasks
        from projects.models import Task
        my_tasks = Task.objects.filter(
            assignee=user,
            project__organization__in=organizations,
        ).exclude(
            status__in=['completed', 'cancelled', 'archived']
        ).select_related('project', 'sprint').order_by('due_date')[:10]

        # Get upcoming sprints
        from agile.models import Sprint
        upcoming_sprints = Sprint.objects.filter(
            project__organization__in=organizations,
            project__members=user,
            start_date__gte=timezone.now().date(),
            status__in=['planned', 'active'],
        ).select_related('project').order_by('start_date')[:5]

        context.update({
            'organizations': organizations,
            'recent_projects': recent_projects,
            'my_tasks': my_tasks,
            'upcoming_sprints': upcoming_sprints,
        })
        return context


class HealthCheckView(View):
    """Health check endpoint."""

    def get(self, request):
        checks = {
            'database': self._check_database(),
            'cache': self._check_cache(),
            'storage': self._check_storage(),
        }

        all_healthy = all(checks.values())
        status_code = 200 if all_healthy else 503

        return JsonResponse({
            'status': 'healthy' if all_healthy else 'unhealthy',
            'checks': checks,
            'timestamp': timezone.now().isoformat(),
            'version': getattr(settings, 'VERSION', '1.0.0'),
        }, status=status_code)

    def _check_database(self):
        try:
            from django.db import connection
            with connection.cursor() as cursor:
                cursor.execute('SELECT 1')
            return True
        except Exception:
            return False

    def _check_cache(self):
        try:
            from django.core.cache import cache
            cache.set('health_check', 'ok', 10)
            return cache.get('health_check') == 'ok'
        except Exception:
            return False

    def _check_storage(self):
        try:
            from django.core.files.storage import default_storage
            test_file = 'health_check.txt'
            default_storage.save(test_file, b'ok')
            default_storage.delete(test_file)
            return True
        except Exception:
            return False


@method_decorator(csrf_exempt, name='dispatch')
class WebhookReceiverView(View):
    """Generic webhook receiver."""

    def post(self, request, provider):
        from webhooks.handlers import handle_webhook
        try:
            result = handle_webhook(provider, request)
            return JsonResponse({'status': 'ok', 'result': result})
        except Exception as e:
            logger.error('Webhook error', provider=provider, error=str(e))
            return JsonResponse({'status': 'error', 'message': str(e)}, status=500)


class SetOrganizationView(LoginRequiredMixin, View):
    """Set current organization in session."""

    def post(self, request):
        org_id = request.POST.get('organization_id')
        if org_id:
            from accounts.models import Organization
            try:
                org = Organization.objects.get(id=org_id, members=request.user, is_active=True)
                request.session['current_organization_id'] = str(org.id)
                return JsonResponse({'status': 'ok', 'organization': str(org.id)})
            except Organization.DoesNotExist:
                return JsonResponse({'status': 'error', 'message': 'Organization not found'}, status=404)
        return JsonResponse({'status': 'error', 'message': 'Organization ID required'}, status=400)


class SetProjectView(LoginRequiredMixin, View):
    """Set current project in session."""

    def post(self, request):
        project_id = request.POST.get('project_id')
        if project_id:
            from projects.models import Project
            try:
                project = Project.objects.get(
                    id=project_id,
                    organization=request.organization,
                    members=request.user,
                    is_active=True
                )
                request.session['current_project_id'] = str(project.id)
                return JsonResponse({'status': 'ok', 'project': str(project.id)})
            except Project.DoesNotExist:
                return JsonResponse({'status': 'error', 'message': 'Project not found'}, status=404)
        return JsonResponse({'status': 'error', 'message': 'Project ID required'}, status=400)


class SearchView(LoginRequiredMixin, View):
    """Global search."""

    def get(self, request):
        query = request.GET.get('q', '').strip()
        if not query or len(query) < 2:
            return JsonResponse({'results': []})

        from core.utils import get_user_projects
        projects = get_user_projects(request.user, request.organization)

        results = {
            'projects': [],
            'tasks': [],
            'documents': [],
            'users': [],
        }

        # Search projects
        from projects.models import Project
        projects_qs = projects.filter(name__icontains=query)[:5]
        results['projects'] = [
            {'id': str(p.id), 'name': p.name, 'key': p.key, 'url': p.get_absolute_url()}
            for p in projects_qs
        ]

        # Search tasks
        from projects.models import Task
        tasks_qs = Task.objects.filter(
            project__in=projects,
        ).filter(
            models.Q(title__icontains=query) | models.Q(key__icontains=query)
        ).select_related('project')[:10]
        results['tasks'] = [
            {'id': str(t.id), 'key': t.key, 'title': t.title, 'project': t.project.name, 'url': t.get_absolute_url()}
            for t in tasks_qs
        ]

        # Search documents
        from documents.models import Document
        docs_qs = Document.objects.filter(
            project__in=projects,
            title__icontains=query
        ).select_related('project')[:5]
        results['documents'] = [
            {'id': str(d.id), 'title': d.title, 'project': d.project.name, 'url': d.get_absolute_url()}
            for d in docs_qs
        ]

        # Search users
        from accounts.models import User
        users_qs = User.objects.filter(
            organizations=request.organization,
            is_active=True
        ).filter(
            models.Q(username__icontains=query) |
            models.Q(email__icontains=query) |
            models.Q(first_name__icontains=query) |
            models.Q(last_name__icontains=query)
        )[:5]
        results['users'] = [
            {'id': str(u.id), 'name': u.get_full_name() or u.username, 'email': u.email, 'avatar': u.avatar_url}
            for u in users_qs
        ]

        return JsonResponse({'results': results})


# Error handlers
def bad_request(request, exception=None):
    return render(request, 'errors/400.html', status=400)


def permission_denied(request, exception=None):
    return render(request, 'errors/403.html', status=403)


def page_not_found(request, exception=None):
    return render(request, 'errors/404.html', status=404)


def server_error(request):
    return render(request, 'errors/500.html', status=500)


# Import models at bottom
from django.db import models