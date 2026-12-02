"""
Serializers for Documents app.
"""
from rest_framework import serializers
from django.db.models import Count
from django.utils import timezone

from documents.models import (
    Folder, Document, DocumentVersion, DocumentApproval,
    WikiPage, WikiPageVersion, DocumentLock, DocumentComment
)
from accounts.serializers import UserSimpleSerializer
from projects.serializers import ProjectSimpleSerializer, TaskSimpleSerializer


class FolderSerializer(serializers.ModelSerializer):
    """Folder serializer."""
    children = serializers.SerializerMethodField()
    document_count = serializers.IntegerField(read_only=True)
    full_path = serializers.CharField(read_only=True)

    class Meta:
        model = Folder
        fields = '__all__'
        read_only_fields = ['id', 'organization', 'project', 'created', 'modified', 'created_by', 'updated_by']

    def get_children(self, obj):
        children = obj.children.filter(is_active=True)
        return FolderSimpleSerializer(children, many=True, context=self.context).data


class FolderSimpleSerializer(serializers.ModelSerializer):
    """Simple folder serializer."""
    children = serializers.SerializerMethodField()
    document_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = Folder
        fields = ['id', 'name', 'description', 'parent', 'children', 'document_count', 'is_public']

    def get_children(self, obj):
        children = obj.children.filter(is_active=True)
        return FolderSimpleSerializer(children, many=True, context=self.context).data


class DocumentVersionSerializer(serializers.ModelSerializer):
    """Document version serializer."""
    created_by = UserSimpleSerializer(read_only=True)

    class Meta:
        model = DocumentVersion
        fields = '__all__'
        read_only_fields = '__all__'


class DocumentApprovalSerializer(serializers.ModelSerializer):
    """Document approval serializer."""
    approver = UserSimpleSerializer(read_only=True)

    class Meta:
        model = DocumentApproval
        fields = '__all__'
        read_only_fields = ['id', 'document', 'version', 'decided_at', 'created', 'modified']


class DocumentSerializer(serializers.ModelSerializer):
    """Document serializer."""
    project = ProjectSimpleSerializer(read_only=True)
    folder = FolderSimpleSerializer(read_only=True)
    folder_id = serializers.UUIDField(write_only=True, required=False, allow_null=True)
    created_by = UserSimpleSerializer(read_only=True)
    updated_by = UserSimpleSerializer(read_only=True)
    related_tasks = TaskSimpleSerializer(many=True, read_only=True)
    related_task_ids = serializers.ListField(child=serializers.UUIDField(), write_only=True, required=False)
    versions = DocumentVersionSerializer(many=True, read_only=True)
    approvals = DocumentApprovalSerializer(many=True, read_only=True)
    current_approval = serializers.SerializerMethodField()
    lock = serializers.SerializerMethodField()

    class Meta:
        model = Document
        fields = '__all__'
        read_only_fields = ['id', 'project', 'version', 'is_latest', 'previous_version', 'view_count', 'download_count', 'created', 'modified', 'created_by', 'updated_by']

    def get_current_approval(self, obj):
        approval = obj.approvals.filter(status=DocumentApproval.Status.PENDING).first()
        if approval:
            return DocumentApprovalSerializer(approval, context=self.context).data
        return None

    def get_lock(self, obj):
        if hasattr(obj, 'lock') and not obj.lock.is_expired():
            return {
                'locked_by': UserSimpleSerializer(obj.lock.locked_by, context=self.context).data,
                'locked_at': obj.lock.locked_at,
                'expires_at': obj.lock.expires_at,
            }
        return None


class DocumentCreateSerializer(serializers.ModelSerializer):
    """Serializer for creating document."""
    class Meta:
        model = Document
        fields = ['title', 'document_type', 'description', 'content', 'content_html', 'file', 'folder_id', 'tags', 'related_task_ids', 'is_public', 'meta_title', 'meta_description']

    def create(self, validated_data):
        request = self.context['request']
        project = self.context['project']

        validated_data['project'] = project
        validated_data['created_by'] = request.user

        if validated_data.get('file'):
            validated_data['filename'] = validated_data['file'].name
            validated_data['file_size'] = validated_data['file'].size
            from core.utils import get_file_hash
            validated_data['checksum'] = get_file_hash(validated_data['file'])

        return super().create(validated_data)


class DocumentUpdateSerializer(serializers.ModelSerializer):
    """Serializer for updating document (creates new version)."""
    change_summary = serializers.CharField(required=False, allow_blank=True)

    class Meta:
        model = Document
        fields = ['title', 'description', 'content', 'content_html', 'file', 'folder_id', 'tags', 'related_task_ids', 'is_public', 'meta_title', 'meta_description', 'change_summary']

    def update(self, instance, validated_data):
        change_summary = validated_data.pop('change_summary', '')

        # Create version before updating
        DocumentVersion.objects.create(
            document=instance,
            version=instance.version,
            title=instance.title,
            content=instance.content,
            content_html=instance.content_html,
            file=instance.file,
            filename=instance.filename,
            file_size=instance.file_size,
            mime_type=instance.mime_type,
            checksum=instance.checksum,
            change_summary=change_summary or f'Updated to version {instance.version + 1}',
            created_by=self.context['request'].user,
        )

        # Update document
        instance.version += 1
        if validated_data.get('file'):
            validated_data['filename'] = validated_data['file'].name
            validated_data['file_size'] = validated_data['file'].size
            from core.utils import get_file_hash
            validated_data['checksum'] = get_file_hash(validated_data['file'])

        instance = super().update(instance, validated_data)

        # Reset approvals if content changed
        if 'content' in validated_data or 'file' in validated_data:
            instance.approvals.filter(status=DocumentApproval.Status.PENDING).update(
                status=DocumentApproval.Status.CHANGES_REQUESTED,
                decided_at=timezone.now(),
            )

        return instance


class WikiPageVersionSerializer(serializers.ModelSerializer):
    """Wiki page version serializer."""
    created_by = UserSimpleSerializer(read_only=True)

    class Meta:
        model = WikiPageVersion
        fields = '__all__'
        read_only_fields = '__all__'


class WikiPageSerializer(serializers.ModelSerializer):
    """Wiki page serializer."""
    project = ProjectSimpleSerializer(read_only=True)
    parent = serializers.SerializerMethodField()
    parent_id = serializers.UUIDField(write_only=True, required=False, allow_null=True)
    created_by = UserSimpleSerializer(read_only=True)
    updated_by = UserSimpleSerializer(read_only=True)
    children = serializers.SerializerMethodField()
    versions = WikiPageVersionSerializer(many=True, read_only=True)
    lock = serializers.SerializerMethodField()
    full_path = serializers.CharField(read_only=True)

    class Meta:
        model = WikiPage
        fields = '__all__'
        read_only_fields = ['id', 'project', 'view_count', 'created', 'modified', 'created_by', 'updated_by']

    def get_parent(self, obj):
        if obj.parent:
            return {'id': str(obj.parent.id), 'title': obj.parent.title, 'slug': obj.parent.slug}
        return None

    def get_children(self, obj):
        children = obj.children.filter(is_active=True).order_by('order', 'title')
        return WikiPageSimpleSerializer(children, many=True, context=self.context).data

    def get_lock(self, obj):
        if hasattr(obj, 'lock') and not obj.lock.is_expired():
            return {
                'locked_by': UserSimpleSerializer(obj.lock.locked_by, context=self.context).data,
                'locked_at': obj.lock.locked_at,
                'expires_at': obj.lock.expires_at,
            }
        return None


class WikiPageSimpleSerializer(serializers.ModelSerializer):
    """Simple wiki page serializer."""
    children = serializers.SerializerMethodField()

    class Meta:
        model = WikiPage
        fields = ['id', 'title', 'slug', 'status', 'order', 'show_in_sidebar', 'children']

    def get_children(self, obj):
        children = obj.children.filter(is_active=True).order_by('order', 'title')
        return WikiPageSimpleSerializer(children, many=True, context=self.context).data


class WikiPageCreateSerializer(serializers.ModelSerializer):
    """Serializer for creating wiki page."""
    class Meta:
        model = WikiPage
        fields = ['title', 'slug', 'content', 'parent_id', 'order', 'show_in_sidebar', 'tags', 'meta_title', 'meta_description']

    def validate_slug(self, value):
        project = self.context['project']
        if WikiPage.objects.filter(project=project, slug=value).exists():
            raise serializers.ValidationError('This slug is already taken in this project')
        return value

    def create(self, validated_data):
        request = self.context['request']
        project = self.context['project']

        validated_data['project'] = project
        validated_data['created_by'] = request.user

        # Convert markdown to HTML
        import markdown
        validated_data['content_html'] = markdown.markdown(
            validated_data['content'],
            extensions=['codehilite', 'fenced_code', 'tables', 'toc']
        )

        return super().create(validated_data)


class WikiPageUpdateSerializer(serializers.ModelSerializer):
    """Serializer for updating wiki page (creates new version)."""
    change_summary = serializers.CharField(required=False, allow_blank=True)

    class Meta:
        model = WikiPage
        fields = ['title', 'content', 'parent_id', 'order', 'show_in_sidebar', 'tags', 'meta_title', 'meta_description', 'change_summary']

    def update(self, instance, validated_data):
        change_summary = validated_data.pop('change_summary', '')

        # Create version before updating
        WikiPageVersion.objects.create(
            page=instance,
            version=instance.versions.count() + 1,
            title=instance.title,
            content=instance.content,
            content_html=instance.content_html,
            change_summary=change_summary or f'Updated to version {instance.versions.count() + 2}',
            created_by=self.context['request'].user,
        )

        # Convert markdown to HTML if content changed
        if 'content' in validated_data:
            import markdown
            validated_data['content_html'] = markdown.markdown(
                validated_data['content'],
                extensions=['codehilite', 'fenced_code', 'tables', 'toc']
            )

        instance = super().update(instance, validated_data)
        return instance


class DocumentLockSerializer(serializers.ModelSerializer):
    """Document lock serializer."""
    locked_by = UserSimpleSerializer(read_only=True)

    class Meta:
        model = DocumentLock
        fields = '__all__'
        read_only_fields = '__all__'


class DocumentLockCreateSerializer(serializers.Serializer):
    """Serializer for creating document lock."""
    document_id = serializers.UUIDField(required=False)
    wiki_page_id = serializers.UUIDField(required=False)
    duration_minutes = serializers.IntegerField(default=30, min_value=1, max_value=1440)

    def validate(self, attrs):
        if not attrs.get('document_id') and not attrs.get('wiki_page_id'):
            raise serializers.ValidationError('Either document_id or wiki_page_id required')
        if attrs.get('document_id') and attrs.get('wiki_page_id'):
            raise serializers.ValidationError('Only one of document_id or wiki_page_id allowed')
        return attrs


class DocumentCommentSerializer(serializers.ModelSerializer):
    """Document comment serializer."""
    created_by = UserSimpleSerializer(read_only=True)
    resolved_by = UserSimpleSerializer(read_only=True)
    mentions = UserSimpleSerializer(many=True, read_only=True)
    replies = serializers.SerializerMethodField()

    class Meta:
        model = DocumentComment
        fields = '__all__'
        read_only_fields = ['id', 'resolved', 'resolved_by', 'resolved_at', 'created', 'modified']

    def get_replies(self, obj):
        replies = obj.replies.all()
        return DocumentCommentSerializer(replies, many=True, context=self.context).data


# Search serializer
class DocumentSearchSerializer(serializers.Serializer):
    """Document search result serializer."""
    id = serializers.UUIDField()
    title = serializers.CharField()
    document_type = serializers.CharField()
    project = ProjectSimpleSerializer()
    folder = FolderSimpleSerializer()
    status = serializers.CharField()
    snippet = serializers.CharField()
    modified = serializers.DateTimeField()