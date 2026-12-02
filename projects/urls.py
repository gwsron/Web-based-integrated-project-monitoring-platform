"""
URLs for Projects app.
"""
from django.urls import path, include
from rest_framework.routers import DefaultRouter
from rest_framework_nested import routers

from projects.views import (
    ProjectViewSet, TaskTypeViewSet, WorkflowViewSet,
    ComponentViewSet, VersionViewSet, LabelViewSet,
    TaskViewSet, CommentViewSet, AttachmentViewSet,
)

# Main router
router = DefaultRouter()
router.register(r'projects', ProjectViewSet, basename='project')
router.register(r'task-types', TaskTypeViewSet, basename='task-type')
router.register(r'workflows', WorkflowViewSet, basename='workflow')
router.register(r'components', ComponentViewSet, basename='component')
router.register(r'versions', VersionViewSet, basename='version')
router.register(r'labels', LabelViewSet, basename='label')
router.register(r'tasks', TaskViewSet, basename='task')
router.register(r'comments', CommentViewSet, basename='comment')
router.register(r'attachments', AttachmentViewSet, basename='attachment')

# Nested routes for projects
project_router = routers.NestedSimpleRouter(router, r'projects', lookup='project')
project_router.register(r'tasks', TaskViewSet, basename='project-tasks')
project_router.register(r'components', ComponentViewSet, basename='project-components')
project_router.register(r'versions', VersionViewSet, basename='project-versions')
project_router.register(r'labels', LabelViewSet, basename='project-labels')
project_router.register(r'task-types', TaskTypeViewSet, basename='project-task-types')

# Nested routes for tasks
task_router = routers.NestedSimpleRouter(project_router, r'tasks', lookup='task')
task_router.register(r'comments', CommentViewSet, basename='task-comments')
task_router.register(r'attachments', AttachmentViewSet, basename='task-attachments')
task_router.register(r'subtasks', TaskViewSet, basename='task-subtasks')

urlpatterns = [
    path('', include(router.urls)),
    path('', include(project_router.urls)),
    path('', include(task_router.urls)),
]