"""
Views for Documents app.
"""
from rest_framework import viewsets, status, filters
from rest_framework.decorators import action
from rest_framework.response import Response
from django_filters.rest_framework import DjangoFilterBackend
from django.db.models import Q
from django.utils import timezone

from documents.models import (
    Folder, Document, DocumentVersion, DocumentApproval,
    WikiPage, WikiPageVersion, DocumentLock, DocumentComment
)
from documents.serializers import (
    FolderSerializer, FolderSimpleSerializer,
    DocumentSerializer, DocumentCreateSerializer, DocumentUpdateSerializer,
    DocumentVersionSerializer, DocumentApprovalSerializer,
    WikiPageSerializer, WikiPageSimpleSerializer, WikiPageCreateSerializer, WikiPageUpdateSerializer,
    DocumentLockSerializer, DocumentLockCreateSerializer,
    DocumentCommentSerializer,
)
from core.permissions import IsProjectMember, IsProjectManager


class FolderViewSet(viewsets.ModelViewSet):
    """ViewSet for Folder management."""
    queryset = Folder.objects.filter(is_active=True).select_related('project', 'organization', 'parent')
    serializer_class = FolderSerializer
    permission_classes = [IsProjectMember]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    search_fields = ['name', 'description']
    filterset_fields = ['project', 'parent', 'is_public']
    ordering = ['project', 'tree_id', 'lft']

    def get_serializer_class(self):
        if self.action == 'list':
            return FolderSimpleSerializer
        return FolderSerializer

    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return self.queryset

        project_ids = user.projects.filter(is_active=True).values_list('id', flat=True)
        org_ids = user.organizations.filter(is_active=True).values_list('id', flat=True)

        return self.queryset.filter(
            Q(project_id__in=project_ids) | Q(organization_id__in=org_ids, project__isnull=True)
        )

    def perform_create(self, serializer):
        project = self.get_project()
        serializer.save(project=project)

    def get_project(self):
        project_id = self.request.data.get('project') or self.request.query_params.get('project')
        if not project_id and hasattr(self.request, 'project'):
            project_id = self.request.project.id
        if project_id:
            from projects.models import Project
            return Project.objects.get(id=project_id)
        return None

    @action(detail=True, methods=['get'])
    def tree(self, request, pk=None):
        """Get folder tree."""
        folder = self.get_object()
        tree = self._build_tree(folder)
        return Response(tree)

    def _build_tree(self, folder):
        children = folder.children.filter(is_active=True).order_by('name')
        return {
            'id': str(folder.id),
            'name': folder.name,
            'description': folder.description,
            'children': [self._build_tree(c) for c in children],
        }


class DocumentViewSet(viewsets.ModelViewSet):
    """ViewSet for Document management."""
    queryset = Document.objects.filter(is_active=True).select_related(
        'project', 'folder', 'created_by', 'updated_by', 'previous_version'
    ).prefetch_related('related_tasks', 'versions', 'approvals', 'lock')
    serializer_class = DocumentSerializer
    permission_classes = [IsProjectMember]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    search_fields = ['title', 'description', 'content', 'tags', 'filename']
    filterset_fields = ['project', 'folder', 'document_type', 'status']
    ordering_fields = ['title', 'created', 'modified', 'version', 'view_count']
    ordering = ['-modified']

    def get_serializer_class(self):
        if self.action == 'create':
            return DocumentCreateSerializer
        elif self.action in ['update', 'partial_update']:
            return DocumentUpdateSerializer
        return DocumentSerializer

    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return self.queryset

        project_ids = user.projects.filter(is_active=True).values_list('id', flat=True)
        return self.queryset.filter(project_id__in=project_ids)

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context['project'] = getattr(self.request, 'project', None)
        return context

    def perform_create(self, serializer):
        project = self.get_project()
        serializer.save(project=project)

    def get_project(self):
        project_id = self.request.data.get('project') or self.request.query_params.get('project')
        if not project_id and hasattr(self.request, 'project'):
            project_id = self.request.project.id
        if project_id:
            from projects.models import Project
            return Project.objects.get(id=project_id)
        return None

    @action(detail=True, methods=['post'])
    def lock(self, request, pk=None):
        """Lock document for editing."""
        document = self.get_object()

        # Check existing lock
        if hasattr(document, 'lock') and not document.lock.is_expired():
            return Response({'detail': 'Document already locked', 'lock': DocumentLockSerializer(document.lock).data}, status=status.HTTP_400_BAD_REQUEST)

        serializer = DocumentLockCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        duration = timezone.timedelta(minutes=serializer.validated_data['duration_minutes'])
        lock = DocumentLock.objects.create(
            document=document,
            locked_by=request.user,
            expires_at=timezone.now() + duration,
        )

        return Response(DocumentLockSerializer(lock).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['post'])
    def unlock(self, request, pk=None):
        """Unlock document."""
        document = self.get_object()

        if not hasattr(document, 'lock'):
            return Response({'detail': 'Document not locked'}, status=status.HTTP_400_BAD_REQUEST)

        if document.lock.locked_by != request.user and not request.user.is_superuser:
            return Response({'detail': 'Only lock owner can unlock'}, status=status.HTTP_403_FORBIDDEN)

        document.lock.delete()
        return Response({'detail': 'Document unlocked'})

    @action(detail=True, methods=['get'])
    def versions(self, request, pk=None):
        """Get document versions."""
        document = self.get_object()
        versions = document.versions.all()
        serializer = DocumentVersionSerializer(versions, many=True, context={'request': request})
        return Response(serializer.data)

    @action(detail=True, methods=['post'])
    def restore_version(self, request, pk=None):
        """Restore document to a previous version."""
        document = self.get_object()
        version_id = request.data.get('version_id')

        try:
            version = DocumentVersion.objects.get(id=version_id, document=document)
        except DocumentVersion.DoesNotExist:
            return Response({'detail': 'Version not found'}, status=status.HTTP_404_NOT_FOUND)

        # Create new version from current before restoring
        DocumentVersion.objects.create(
            document=document,
            version=document.version,
            title=document.title,
            content=document.content,
            content_html=document.content_html,
            file=document.file,
            filename=document.filename,
            file_size=document.file_size,
            mime_type=document.mime_type,
            checksum=document.checksum,
            change_summary=f'Backup before restoring to v{version.version}',
            created_by=request.user,
        )

        # Restore
        document.version += 1
        document.title = version.title
        document.content = version.content
        document.content_html = version.content_html
        document.file = version.file
        document.filename = version.filename
        document.file_size = version.file_size
        document.mime_type = version.mime_type
        document.checksum = version.checksum
        document.save()

        return Response(DocumentSerializer(document, context={'request': request}).data)

    @action(detail=True, methods=['post'])
    def request_approval(self, request, pk=None):
        """Request approval for document."""
        document = self.get_object()
        approver_id = request.data.get('approver_id')
        due_date = request.data.get('due_date')

        if not approver_id:
            return Response({'detail': 'approver_id required'}, status=status.HTTP_400_BAD_REQUEST)

        from accounts.models import User
        try:
            approver = User.objects.get(id=approver_id)
        except User.DoesNotExist:
            return Response({'detail': 'Approver not found'}, status=status.HTTP_404_NOT_FOUND)

        approval = DocumentApproval.objects.create(
            document=document,
            version=document.version,
            approver=approver,
            due_date=due_date,
        )

        # Update document status
        document.status = Document.Status.IN_REVIEW
        document.save(update_fields=['status', 'modified'])

        # TODO: Send notification

        return Response(DocumentApprovalSerializer(approval, context={'request': request}).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['post'])
    def download(self, request, pk=None):
        """Track document download."""
        document = self.get_object()
        if document.file:
            document.download_count += 1
            document.save(update_fields=['download_count'])

        return Response({'download_url': request.build_absolute_uri(document.file.url)})

    @action(detail=True, methods=['get'])
    def comments(self, request, pk=None):
        """Get document comments."""
        document = self.get_object()
        comments = document.document_comments.filter(parent__isnull=True).select_related('created_by', 'resolved_by').prefetch_related('mentions')
        serializer = DocumentCommentSerializer(comments, many=True, context={'request': request})
        return Response(serializer.data)

    @action(detail=True, methods=['post'])
    def add_comment(self, request, pk=None):
        """Add comment to document."""
        document = self.get_object()
        serializer = DocumentCommentSerializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        serializer.save(document=document)
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    @action(detail=False, methods=['get'])
    def search(self, request):
        """Search documents."""
        query = request.query_params.get('q', '')
        if not query or len(query) < 2:
            return Response({'results': []})

        project_id = request.query_params.get('project_id')
        if not project_id and hasattr(request, 'project'):
            project_id = request.project.id

        qs = self.get_queryset()
        if project_id:
            qs = qs.filter(project_id=project_id)

        # Search in title, description, content, tags
        qs = qs.filter(
            Q(title__icontains=query) |
            Q(description__icontains=query) |
            Q(content__icontains=query) |
            Q(tags__icontains=query)
        )[:20]

        results = []
        for doc in qs:
            results.append({
                'id': str(doc.id),
                'title': doc.title,
                'document_type': doc.document_type,
                'project': {'id': str(doc.project.id), 'key': doc.project.key},
                'folder': {'id': str(doc.folder.id), 'name': doc.folder.name} if doc.folder else None,
                'status': doc.status,
                'snippet': doc.description[:200] or doc.content[:200],
                'modified': doc.modified,
            })

        return Response({'results': results})


class WikiPageViewSet(viewsets.ModelViewSet):
    """ViewSet for Wiki Page management."""
    queryset = WikiPage.objects.filter(is_active=True).select_related('project', 'parent', 'created_by', 'updated_by').prefetch_related('children', 'versions', 'lock')
    serializer_class = WikiPageSerializer
    permission_classes = [IsProjectMember]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    search_fields = ['title', 'content', 'tags']
    filterset_fields = ['project', 'parent', 'status']
    ordering_fields = ['title', 'order', 'created', 'modified', 'view_count']
    ordering = ['project', 'parent', 'order', 'title']

    def get_serializer_class(self):
        if self.action == 'list':
            return WikiPageSimpleSerializer
        elif self.action == 'create':
            return WikiPageCreateSerializer
        elif self.action in ['update', 'partial_update']:
            return WikiPageUpdateSerializer
        return WikiPageSerializer

    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return self.queryset

        project_ids = user.projects.filter(is_active=True).values_list('id', flat=True)
        return self.queryset.filter(project_id__in=project_ids)

    @action(detail=True, methods=['post'])
    def lock(self, request, pk=None):
        """Lock wiki page for editing."""
        page = self.get_object()

        if hasattr(page, 'lock') and not page.lock.is_expired():
            return Response({'detail': 'Page already locked', 'lock': DocumentLockSerializer(page.lock).data}, status=status.HTTP_400_BAD_REQUEST)

        serializer = DocumentLockCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        duration = timezone.timedelta(minutes=serializer.validated_data['duration_minutes'])
        lock = DocumentLock.objects.create(
            wiki_page=page,
            locked_by=request.user,
            expires_at=timezone.now() + duration,
        )

        return Response(DocumentLockSerializer(lock).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['post'])
    def unlock(self, request, pk=None):
        """Unlock wiki page."""
        page = self.get_object()

        if not hasattr(page, 'lock'):
            return Response({'detail': 'Page not locked'}, status=status.HTTP_400_BAD_REQUEST)

        if page.lock.locked_by != request.user and not request.user.is_superuser:
            return Response({'detail': 'Only lock owner can unlock'}, status=status.HTTP_403_FORBIDDEN)

        page.lock.delete()
        return Response({'detail': 'Page unlocked'})

    @action(detail=True, methods=['get'])
    def versions(self, request, pk=None):
        """Get wiki page versions."""
        page = self.get_object()
        versions = page.versions.all()
        serializer = WikiPageVersionSerializer(versions, many=True, context={'request': request})
        return Response(serializer.data)

    @action(detail=True, methods=['post'])
    def restore_version(self, request, pk=None):
        """Restore wiki page to a previous version."""
        page = self.get_object()
        version_id = request.data.get('version_id')

        try:
            version = WikiPageVersion.objects.get(id=version_id, page=page)
        except WikiPageVersion.DoesNotExist:
            return Response({'detail': 'Version not found'}, status=status.HTTP_404_NOT_FOUND)

        # Create new version from current before restoring
        WikiPageVersion.objects.create(
            page=page,
            version=page.versions.count() + 1,
            title=page.title,
            content=page.content,
            content_html=page.content_html,
            change_summary=f'Backup before restoring to v{version.version}',
            created_by=request.user,
        )

        # Restore
        page.title = version.title
        page.content = version.content
        page.content_html = version.content_html
        page.save()

        return Response(WikiPageSerializer(page, context={'request': request}).data)

    @action(detail=True, methods=['get'])
    def tree(self, request, pk=None):
        """Get wiki tree for project."""
        page = self.get_object()
        project = page.project

        # Get all pages for project
        pages = WikiPage.objects.filter(project=project, is_active=True).select_related('parent')
        tree = self._build_tree(pages, None)
        return Response(tree)

    def _build_tree(self, pages, parent):
        children = [p for p in pages if p.parent_id == (parent.id if parent else None)]
        result = []
        for child in children:
            result.append({
                'id': str(child.id),
                'title': child.title,
                'slug': child.slug,
                'status': child.status,
                'children': self._build_tree(pages, child),
            })
        return result

    @action(detail=False, methods=['get'])
    def sidebar(self, request):
        """Get wiki sidebar structure."""
        project_id = request.query_params.get('project_id')
        if not project_id and hasattr(request, 'project'):
            project_id = request.project.id

        if not project_id:
            return Response({'detail': 'project_id required'}, status=status.HTTP_400_BAD_REQUEST)

        pages = WikiPage.objects.filter(
            project_id=project_id,
            is_active=True,
            show_in_sidebar=True,
            status=WikiPage.Status.PUBLISHED
        ).select_related('parent').order_by('parent', 'order', 'title')

        tree = self._build_tree(pages, None)
        return Response(tree)


class DocumentApprovalViewSet(viewsets.ModelViewSet):
    """ViewSet for Document Approval management."""
    queryset = DocumentApproval.objects.select_related('document', 'approver')
    serializer_class = DocumentApprovalSerializer
    permission_classes = [IsProjectMember]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ['document', 'status']
    ordering = ['-created']

    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return self.queryset

        # Show approvals where user is approver or document owner
        return self.queryset.filter(
            Q(approver=user) | Q(document__created_by=user)
        ).distinct()

    @action(detail=True, methods=['post'])
    def approve(self, request, pk=None):
        """Approve document."""
        approval = self.get_object()
        if approval.approver != request.user and not request.user.is_superuser:
            return Response({'detail': 'Not authorized'}, status=status.HTTP_403_FORBIDDEN)

        if approval.status != DocumentApproval.Status.PENDING:
            return Response({'detail': 'Approval already decided'}, status=status.HTTP_400_BAD_REQUEST)

        comments = request.data.get('comments', '')
        approval.approve(request.user, comments)

        # Check if all approvals are done
        document = approval.document
        pending = document.approvals.filter(status=DocumentApproval.Status.PENDING).count()
        if pending == 0:
            document.status = Document.Status.APPROVED
            document.save(update_fields=['status', 'modified'])

        return Response(DocumentApprovalSerializer(approval, context={'request': request}).data)

    @action(detail=True, methods=['post'])
    def reject(self, request, pk=None):
        """Reject document."""
        approval = self.get_object()
        if approval.approver != request.user and not request.user.is_superuser:
            return Response({'detail': 'Not authorized'}, status=status.HTTP_403_FORBIDDEN)

        if approval.status != DocumentApproval.Status.PENDING:
            return Response({'detail': 'Approval already decided'}, status=status.HTTP_400_BAD_REQUEST)

        comments = request.data.get('comments', '')
        approval.reject(request.user, comments)

        # Update document status
        document = approval.document
        document.status = Document.Status.DRAFT
        document.save(update_fields=['status', 'modified'])

        return Response(DocumentApprovalSerializer(approval, context={'request': request}).data)

    @action(detail=True, methods=['post'])
    def request_changes(self, request, pk=None):
        """Request changes."""
        approval = self.get_object()
        if approval.approver != request.user and not request.user.is_superuser:
            return Response({'detail': 'Not authorized'}, status=status.HTTP_403_FORBIDDEN)

        if approval.status != DocumentApproval.Status.PENDING:
            return Response({'detail': 'Approval already decided'}, status=status.HTTP_400_BAD_REQUEST)

        comments = request.data.get('comments', '')
        approval.request_changes(request.user, comments)

        return Response(DocumentApprovalSerializer(approval, context={'request': request}).data)