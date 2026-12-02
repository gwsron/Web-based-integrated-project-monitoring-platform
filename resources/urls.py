"""
URLs for Resources app.
"""
from django.urls import path, include
from rest_framework.routers import DefaultRouter
from rest_framework_nested import routers

from resources.views import (
    ResourceViewSet, CapacityViewSet, AllocationViewSet,
    TimesheetViewSet, TimesheetEntryViewSet,
    HolidayViewSet, WorkLogViewSet, ResourceRequestViewSet,
    UtilizationViewSet,
)

# Main router
router = DefaultRouter()
router.register(r'resources', ResourceViewSet, basename='resource')
router.register(r'capacities', CapacityViewSet, basename='capacity')
router.register(r'allocations', AllocationViewSet, basename='allocation')
router.register(r'timesheets', TimesheetViewSet, basename='timesheet')
router.register(r'timesheet-entries', TimesheetEntryViewSet, basename='timesheet-entry')
router.register(r'holidays', HolidayViewSet, basename='holiday')
router.register(r'worklogs', WorkLogViewSet, basename='worklog')
router.register(r'resource-requests', ResourceRequestViewSet, basename='resource-request')
router.register(r'utilization', UtilizationViewSet, basename='utilization')

# Nested routes
resource_router = routers.NestedSimpleRouter(router, r'resources', lookup='resource')
resource_router.register(r'allocations', AllocationViewSet, basename='resource-allocations')
resource_router.register(r'capacities', CapacityViewSet, basename='resource-capacities')
resource_router.register(r'timesheets', TimesheetViewSet, basename='resource-timesheets')

project_router = routers.NestedSimpleRouter(router, r'projects', lookup='project')
# No direct nested routes for resources under projects

urlpatterns = [
    path('', include(router.urls)),
    path('', include(resource_router.urls)),
]