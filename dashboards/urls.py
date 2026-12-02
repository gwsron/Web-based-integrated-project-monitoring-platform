"""
URLs for Dashboards app.
"""
from django.urls import path, include
from rest_framework.routers import DefaultRouter
from rest_framework_nested import routers

from dashboards.views import (
    DashboardViewSet, WidgetViewSet, ReportViewSet,
    ReportExecutionViewSet, ChartViewSet,
    DashboardTemplateViewSet, SavedFilterViewSet,
)

# Main router
router = DefaultRouter()
router.register(r'dashboards', DashboardViewSet, basename='dashboard')
router.register(r'widgets', WidgetViewSet, basename='widget')
router.register(r'reports', ReportViewSet, basename='report')
router.register(r'report-executions', ReportExecutionViewSet, basename='report-execution')
router.register(r'charts', ChartViewSet, basename='chart')
router.register(r'dashboard-templates', DashboardTemplateViewSet, basename='dashboard-template')
router.register(r'saved-filters', SavedFilterViewSet, basename='saved-filter')

# Nested routes
dashboard_router = routers.NestedSimpleRouter(router, r'dashboards', lookup='dashboard')
dashboard_router.register(r'widgets', WidgetViewSet, basename='dashboard-widgets')

urlpatterns = [
    path('', include(router.urls)),
    path('', include(dashboard_router.urls)),
]