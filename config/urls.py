"""
Main URL Configuration for Project Monitoring Platform.
"""
from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from django.views.generic import TemplateView, RedirectView
from django.http import JsonResponse
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny

from drf_spectacular.views import (
    SpectacularAPIView,
    SpectacularRedocView,
    SpectacularSwaggerView,
)


# Health check endpoint
@api_view(['GET'])
@permission_classes([AllowAny])
def health_check(request):
    """Health check endpoint for load balancers."""
    return JsonResponse({
        'status': 'healthy',
        'version': '1.0.0',
    })


# API Root
@api_view(['GET'])
@permission_classes([AllowAny])
def api_root(request):
    """API root endpoint with available endpoints."""
    return JsonResponse({
        'name': 'Project Monitoring Platform API',
        'version': '1.0.0',
        'endpoints': {
            'auth': request.build_absolute_uri('/api/v1/auth/'),
            'organizations': request.build_absolute_uri('/api/v1/organizations/'),
            'projects': request.build_absolute_uri('/api/v1/projects/'),
            'tasks': request.build_absolute_uri('/api/v1/tasks/'),
            'sprints': request.build_absolute_uri('/api/v1/sprints/'),
            'boards': request.build_absolute_uri('/api/v1/boards/'),
            'dashboards': request.build_absolute_uri('/api/v1/dashboards/'),
            'resources': request.build_absolute_uri('/api/v1/resources/'),
            'finance': request.build_absolute_uri('/api/v1/finance/'),
            'documents': request.build_absolute_uri('/api/v1/documents/'),
            'collaboration': request.build_absolute_uri('/api/v1/collaboration/'),
            'risks': request.build_absolute_uri('/api/v1/risks/'),
            'integrations': request.build_absolute_uri('/api/v1/integrations/'),
            'webhooks': request.build_absolute_uri('/api/v1/webhooks/'),
        },
        'documentation': {
            'swagger': request.build_absolute_uri('/api/docs/'),
            'redoc': request.build_absolute_uri('/api/redoc/'),
            'schema': request.build_absolute_uri('/api/schema/'),
        },
    })


urlpatterns = [
    # Health Check
    path('health/', health_check, name='health_check'),

    # Admin
    path('admin/', admin.site.urls),

    # API v1
    path('api/v1/', api_root, name='api_root'),
    path('api/v1/auth/', include('accounts.urls.api')),
    path('api/v1/organizations/', include('accounts.urls.organizations')),
    path('api/v1/projects/', include('projects.urls.api')),
    path('api/v1/tasks/', include('projects.urls.tasks')),
    path('api/v1/sprints/', include('agile.urls.sprints')),
    path('api/v1/boards/', include('agile.urls.boards')),
    path('api/v1/dashboards/', include('dashboards.urls.api')),
    path('api/v1/resources/', include('resources.urls.api')),
    path('api/v1/finance/', include('finance.urls.api')),
    path('api/v1/documents/', include('documents.urls.api')),
    path('api/v1/collaboration/', include('collaboration.urls.api')),
    path('api/v1/risks/', include('risks.urls.api')),
    path('api/v1/integrations/', include('integrations.urls.api')),
    path('api/v1/webhooks/', include('webhooks.urls.api')),

    # API Documentation
    path('api/schema/', SpectacularAPIView.as_view(), name='schema'),
    path('api/docs/', SpectacularSwaggerView.as_view(url_name='schema'), name='swagger-ui'),
    path('api/redoc/', SpectacularRedocView.as_view(url_name='schema'), name='redoc'),

    # Allauth (Authentication)
    path('accounts/', include('allauth.urls')),

    # Django-RQ (if used)
    # path('django-rq/', include('django_rq.urls')),

    # Prometheus metrics
    path('', include('django_prometheus.urls')),

    # Core app views (dashboards, home, etc.)
    path('', include('core.urls')),

    # Webhooks (public endpoints)
    path('webhooks/', include('webhooks.urls.public')),

    # Health check apps
    path('ht/', include('health_check.urls')),
]

# Serve static/media in development
if settings.DEBUG:
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

    # Debug toolbar
    if 'debug_toolbar' in settings.INSTALLED_APPS:
        import debug_toolbar
        urlpatterns = [
            path('__debug__/', include(debug_toolbar.urls)),
        ] + urlpatterns

# Custom error handlers
handler400 = 'core.views.bad_request'
handler403 = 'core.views.permission_denied'
handler404 = 'core.views.page_not_found'
handler500 = 'core.views.server_error'