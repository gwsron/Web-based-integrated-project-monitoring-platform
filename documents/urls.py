"""
URLs for Documents app.
"""
from django.urls import path, include
from rest_framework.routers import DefaultRouter
from rest_framework_nested import routers

from documents.views import (
    FolderViewSet, DocumentViewSet, DocumentApprovalViewSet,
    WikiPageViewSet,
)

# Main router
router = DefaultRouter()
router.register(r'folders', FolderViewSet, basename='folder')
router.register(r'documents', DocumentViewSet, basename='document')
router.register(r'document-approvals', DocumentApprovalViewSet, basename='document-approval')
router.register(r'wiki', WikiPageViewSet, basename='wiki-page')

# Nested routes
project_router = routers.NestedSimpleRouter(router, r'projects', lookup='project')
project_router.register(r'folders', FolderViewSet, basename='project-folders')
project_router.register(r'documents', DocumentViewSet, basename='project-documents')
project_router.register(r'wiki', WikiPageViewSet, basename='project-wiki')

folder_router = routers.NestedSimpleRouter(project_router, r'folders', lookup='folder')
folder_router.register(r'documents', DocumentViewSet, basename='folder-documents')

urlpatterns = [
    path('', include(router.urls)),
    path('', include(project_router.urls)),
    path('', include(folder_router.urls)),
]