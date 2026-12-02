"""
Custom middleware for Project Monitoring Platform.
"""
import time
import logging
from django.utils import timezone
from django.utils.deprecation import MiddlewareMixin
from django.contrib.auth import get_user_model
from django.http import JsonResponse
from django.conf import settings

from core.utils import get_current_organization, get_current_project

logger = logging.getLogger(__name__)
User = get_user_model()


class TimezoneMiddleware(MiddlewareMixin):
    """Set user's timezone for the request."""

    def process_request(self, request):
        if request.user.is_authenticated:
            tz = getattr(request.user, 'timezone', None) or getattr(request.user.profile, 'timezone', None)
            if tz:
                timezone.activate(tz)
                request.timezone = tz
            else:
                timezone.deactivate()
        else:
            # Use session or default
            tz = request.session.get('django_timezone')
            if tz:
                timezone.activate(tz)
            else:
                timezone.deactivate()


class OrganizationMiddleware(MiddlewareMixin):
    """Attach current organization to request."""

    def process_request(self, request):
        request.organization = None
        request.project = None

        if request.user.is_authenticated:
            # Get organization from session or user's default
            org_id = request.session.get('current_organization_id')
            if org_id:
                from accounts.models import Organization
                try:
                    request.organization = Organization.objects.get(id=org_id, members=request.user)
                except Organization.DoesNotExist:
                    request.session.pop('current_organization_id', None)

            # Fallback to first organization
            if not request.organization:
                request.organization = request.user.organizations.first()

            # Get project from session
            if request.organization:
                project_id = request.session.get('current_project_id')
                if project_id:
                    from projects.models import Project
                    try:
                        request.project = Project.objects.get(
                            id=project_id,
                            organization=request.organization
                        )
                    except Project.DoesNotExist:
                        request.session.pop('current_project_id', None)


class RequestLoggingMiddleware(MiddlewareMixin):
    """Log request/response details."""

    def process_request(self, request):
        request._start_time = time.time()
        request._request_id = self._generate_request_id()

    def process_response(self, request, response):
        duration = time.time() - getattr(request, '_start_time', time.time())
        request_id = getattr(request, '_request_id', 'unknown')

        # Log slow requests
        if duration > 1.0:
            logger.warning(
                'Slow request',
                extra={
                    'request_id': request_id,
                    'method': request.method,
                    'path': request.path,
                    'duration': duration,
                    'status': response.status_code,
                    'user': getattr(request.user, 'id', None) if request.user.is_authenticated else None,
                }
            )

        # Add headers
        response['X-Request-ID'] = request_id
        response['X-Response-Time'] = f'{duration:.3f}s'

        return response

    def _generate_request_id(self):
        import uuid
        return str(uuid.uuid4())[:8]


class SecurityHeadersMiddleware(MiddlewareMixin):
    """Add security headers to responses."""

    def process_response(self, request, response):
        # CSP header
        if not settings.DEBUG:
            csp = (
                "default-src 'self'; "
                "script-src 'self' 'unsafe-inline' 'unsafe-eval' https://cdn.jsdelivr.net; "
                "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com https://cdn.jsdelivr.net; "
                "font-src 'self' https://fonts.gstatic.com https://cdn.jsdelivr.net; "
                "img-src 'self' data: https:; "
                "connect-src 'self' wss: https:; "
                "frame-ancestors 'none'; "
                "base-uri 'self'; "
                "form-action 'self';"
            )
            response['Content-Security-Policy'] = csp

        # Permissions Policy
        response['Permissions-Policy'] = (
            'geolocation=(), microphone=(), camera=(), '
            'payment=(), usb=(), magnetometer=(), gyroscope=()'
        )

        return response


class APIVersionMiddleware(MiddlewareMixin):
    """Handle API versioning via header."""

    def process_request(self, request):
        if request.path.startswith('/api/'):
            version = request.META.get('HTTP_ACCEPT_VERSION', 'v1')
            request.api_version = version


class MaintenanceModeMiddleware(MiddlewareMixin):
    """Check for maintenance mode."""

    def process_request(self, request):
        from core.models import MaintenanceWindow

        if settings.MAINTENANCE_MODE:
            maintenance = MaintenanceWindow.get_current()
            if maintenance and not request.user.is_superuser:
                if request.path.startswith('/api/'):
                    return JsonResponse(
                        {'error': 'System under maintenance', 'message': maintenance.message},
                        status=503
                    )
                return render(request, 'maintenance.html', {'maintenance': maintenance}, status=503)

        return None


class ImpersonationMiddleware(MiddlewareMixin):
    """Handle user impersonation for admins."""

    def process_request(self, request):
        if request.user.is_authenticated and request.user.is_superuser:
            impersonate_id = request.session.get('impersonate_user_id')
            if impersonate_id:
                try:
                    real_user = User.objects.get(id=impersonate_id)
                    request.real_user = request.user
                    request.user = real_user
                except User.DoesNotExist:
                    request.session.pop('impersonate_user_id', None)