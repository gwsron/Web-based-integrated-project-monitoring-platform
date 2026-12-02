"""
URLs for Agile app.
"""
from django.urls import path, include
from rest_framework.routers import DefaultRouter
from rest_framework_nested import routers

from agile.views import (
    SprintViewSet, BoardViewSet, ColumnViewSet,
    BacklogViewSet, EpicViewSet, RoadmapViewSet,
)

# Main router
router = DefaultRouter()
router.register(r'sprints', SprintViewSet, basename='sprint')
router.register(r'boards', BoardViewSet, basename='board')
router.register(r'columns', ColumnViewSet, basename='column')
router.register(r'backlogs', BacklogViewSet, basename='backlog')
router.register(r'epics', EpicViewSet, basename='epic')
router.register(r'roadmaps', RoadmapViewSet, basename='roadmap')

# Nested routes for projects
project_router = routers.NestedSimpleRouter(router, r'sprints', lookup='sprint')
# No nested routes for sprints currently

# Board nested routes
board_router = routers.NestedSimpleRouter(router, r'boards', lookup='board')
board_router.register(r'columns', ColumnViewSet, basename='board-columns')

urlpatterns = [
    path('', include(router.urls)),
    path('', include(project_router.urls)),
    path('', include(board_router.urls)),
]