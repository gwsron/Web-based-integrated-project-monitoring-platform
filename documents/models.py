"""
Document models for Project Monitoring Platform.
Document, Wiki, Folder, Version, Approval, etc.
"""
import uuid
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from django.conf import settings
from model_utils.models import TimeStampedModel
from simple_history.models import HistoricalRecords
from mptt.models import MPTTModel, TreeForeignKey
from core.models import (
    UUIDModel, TimeStampedUUIDModel, SoftDeleteModel, OwnedModel,
    ProjectMixin, OrderedModel, NamedModel, NamedUUIDModel,
    BaseModel, ProjectBaseModel, OrganizationMixin
)
from projects.models import Project, Task
from accounts.models import User, Organization, Team


class Folder(MPTTModel, TimeStampedUUIDModel, SoftDeleteModel, OwnedModel, OrganizationMixin, ProjectMixin):
    """Document folder (hierarchical)."""

    name = models.CharField(_('name'), max_length=255)
    description = models.TextField(_('description'), blank=True)
    parent = TreeForeignKey(
        'self',
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='children',
        verbose_name=_('parent'),
    )

    # Permissions
    is_public = models.BooleanField(_('public'), default=False)
    allowed_users = models.ManyToManyField(User, related_name='accessible_folders', blank=True)
    allowed_teams = models.ManyToManyField(Team, related_name='accessible_folders', blank=True)

    class MPTTMeta:
        order_insertion_by = ['name']

    class Meta:
        verbose_name = _('folder')
        verbose_name_plural = _('folders')
        ordering = ['tree_id', 'lft']
        indexes = [
            models.Index(fields=['project', 'parent']),
            models.Index(fields=['organization', 'parent']),
        ]

    def __str__(self):
        return self.name

    def get_full_path(self):
        """Get full folder path."""
        ancestors = self.get_ancestors(include_self=True)
        return ' / '.join([a.name for a in ancestors])


class Document(TimeStampedUUIDModel, SoftDeleteModel, OwnedModel, ProjectMixin, StatusModel):
    """Document model."""

    class Status(models.TextChoices):
        DRAFT = 'draft', _('Draft')
        IN_REVIEW = 'in_review', _('In Review')
        APPROVED = 'approved', _('Approved')
        PUBLISHED = 'published', _('Published')
        ARCHIVED = 'archived', _('Archived')

    class Type(models.TextChoices):
        FILE = 'file', _('File')
        WIKI = 'wiki', _('Wiki Page')
        SPEC = 'spec', _('Specification')
        DESIGN = 'design', _('Design Document')
        MEETING_NOTES = 'meeting_notes', _('Meeting Notes')
        RETROSPECTIVE = 'retrospective', _('Retrospective')
        RFC = 'rfc', _('RFC')
        ADR = 'adr', _('Architecture Decision Record')
        RUNBOOK = 'runbook', _('Runbook')
        OTHER = 'other', _('Other')

    # Basic info
    title = models.CharField(_('title'), max_length=500)
    document_type = models.CharField(_('type'), max_length=20, choices=Type.choices, default=Type.FILE)
    description = models.TextField(_('description'), blank=True)

    # Content (for wiki pages)
    content = models.TextField(_('content'), blank=True)
    content_html = models.TextField(_('content HTML'), blank=True)

    # File (for file documents)
    file = models.FileField(_('file'), upload_to='documents/%Y/%m/', blank=True, null=True)
    filename = models.CharField(_('filename'), max_length=255, blank=True)
    file_size = models.PositiveIntegerField(_('file size'), null=True, blank=True)
    mime_type = models.CharField(_('MIME type'), max_length=100, blank=True)
    checksum = models.CharField(_('checksum'), max_length=64, blank=True)

    # Folder
    folder = models.ForeignKey(
        Folder,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='documents',
    )

    # Versioning
    version = models.PositiveIntegerField(_('version'), default=1)
    is_latest = models.BooleanField(_('latest'), default=True)
    previous_version = models.ForeignKey(
        'self',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='next_version',
    )

    # Status
    status = models.CharField(
        _('status'),
        max_length=20,
        choices=Status.choices,
        default=Status.DRAFT,
        db_index=True,
    )

    # Tags
    tags = models.JSONField(_('tags'), default=list, blank=True)

    # Related objects
    related_tasks = models.ManyToManyField(Task, related_name='documents', blank=True)
    related_projects = models.ManyToManyField(Project, related_name='related_documents', blank=True)

    # Permissions
    is_public = models.BooleanField(_('public'), default=False)
    allowed_users = models.ManyToManyField(User, related_name='accessible_documents', blank=True)
    allowed_teams = models.ManyToManyField(Team, related_name='accessible_documents', blank=True)

    # SEO/Metadata
    meta_title = models.CharField(_('meta title'), max_length=255, blank=True)
    meta_description = models.TextField(_('meta description'), blank=True)

    # Stats
    view_count = models.PositiveIntegerField(_('view count'), default=0)
    download_count = models.PositiveIntegerField(_('download count'), default=0)

    history = HistoricalRecords()

    class Meta:
        verbose_name = _('document')
        verbose_name_plural = _('documents')
        ordering = ['project', '-modified']
        indexes = [
            models.Index(fields=['project', 'status']),
            models.Index(fields=['project', 'document_type']),
            models.Index(fields=['folder']),
            models.Index(fields=['status']),
        ]

    def __str__(self):
        return f'{self.project.key if self.project else "Global"} - {self.title}'

    def save(self, *args, **kwargs):
        if self.file and not self.filename:
            self.filename = self.file.name
        if self.file and not self.file_size:
            self.file_size = self.file.size
        if self.file and not self.checksum:
            from core.utils import get_file_hash
            self.checksum = get_file_hash(self.file)
        super().save(*args, **kwargs)

    @property
    def file_extension(self):
        if self.filename:
            return self.filename.split('.')[-1].lower()
        return ''

    @property
    def is_image(self):
        return self.mime_type.startswith('image/') if self.mime_type else False

    @property
    def is_pdf(self):
        return self.mime_type == 'application/pdf'

    def get_absolute_url(self):
        from django.urls import reverse
        if self.document_type == self.Type.WIKI:
            return reverse('documents:wiki_detail', kwargs={'pk': self.pk})
        return reverse('documents:document_detail', kwargs={'pk': self.pk})


class DocumentVersion(TimeStampedUUIDModel, OwnedModel):
    """Document version history."""

    document = models.ForeignKey(
        Document,
        on_delete=models.CASCADE,
        related_name='versions',
    )
    version = models.PositiveIntegerField(_('version'))
    title = models.CharField(_('title'), max_length=500)
    content = models.TextField(_('content'), blank=True)
    content_html = models.TextField(_('content HTML'), blank=True)

    # File snapshot
    file = models.FileField(_('file'), upload_to='document_versions/%Y/%m/', blank=True, null=True)
    filename = models.CharField(_('filename'), max_length=255, blank=True)
    file_size = models.PositiveIntegerField(_('file size'), null=True, blank=True)
    mime_type = models.CharField(_('MIME type'), max_length=100, blank=True)
    checksum = models.CharField(_('checksum'), max_length=64, blank=True)

    # Change summary
    change_summary = models.TextField(_('change summary'), blank=True)

    class Meta:
        verbose_name = _('document version')
        verbose_name_plural = _('document versions')
        ordering = ['document', '-version']
        unique_together = [['document', 'version']]

    def __str__(self):
        return f'{self.document.title} v{self.version}'


class DocumentApproval(TimeStampedUUIDModel, OwnedModel):
    """Document approval workflow."""

    class Status(models.TextChoices):
        PENDING = 'pending', _('Pending')
        APPROVED = 'approved', _('Approved')
        REJECTED = 'rejected', _('Rejected')
        CHANGES_REQUESTED = 'changes_requested', _('Changes Requested')

    document = models.ForeignKey(
        Document,
        on_delete=models.CASCADE,
        related_name='approvals',
    )
    version = models.PositiveIntegerField(_('version'))

    # Approver
    approver = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='document_approvals',
    )

    # Status
    status = models.CharField(
        _('status'),
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
        db_index=True,
    )

    # Comments
    comments = models.TextField(_('comments'), blank=True)

    # Timing
    due_date = models.DateTimeField(_('due date'), null=True, blank=True)
    decided_at = models.DateTimeField(_('decided at'), null=True, blank=True)

    class Meta:
        verbose_name = _('document approval')
        verbose_name_plural = _('document approvals')
        ordering = ['document', '-created']
        indexes = [
            models.Index(fields=['document', 'status']),
            models.Index(fields=['approver', 'status']),
        ]

    def __str__(self):
        return f'{self.document.title} - {self.approver} ({self.status})'

    def approve(self, user, comments=''):
        self.status = self.Status.APPROVED
        self.decided_at = timezone.now()
        self.comments = comments
        self.save(update_fields=['status', 'decided_at', 'comments', 'modified'])

    def reject(self, user, comments=''):
        self.status = self.Status.REJECTED
        self.decided_at = timezone.now()
        self.comments = comments
        self.save(update_fields=['status', 'decided_at', 'comments', 'modified'])

    def request_changes(self, user, comments=''):
        self.status = self.Status.CHANGES_REQUESTED
        self.decided_at = timezone.now()
        self.comments = comments
        self.save(update_fields=['status', 'decided_at', 'comments', 'modified'])


class WikiPage(TimeStampedUUIDModel, SoftDeleteModel, OwnedModel, ProjectMixin, StatusModel):
    """Wiki page (markdown content)."""

    class Status(models.TextChoices):
        DRAFT = 'draft', _('Draft')
        PUBLISHED = 'published', _('Published')
        ARCHIVED = 'archived', _('Archived')

    title = models.CharField(_('title'), max_length=255)
    slug = models.SlugField(_('slug'), max_length=255)
    content = models.TextField(_('content'))
    content_html = models.TextField(_('content HTML'), blank=True)

    # Hierarchy
    parent = models.ForeignKey(
        'self',
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='children',
    )

    # Navigation
    order = models.PositiveIntegerField(_('order'), default=0)
    show_in_sidebar = models.BooleanField(_('show in sidebar'), default=True)

    # Status
    status = models.CharField(
        _('status'),
        max_length=20,
        choices=Status.choices,
        default=Status.DRAFT,
        db_index=True,
    )

    # Tags
    tags = models.JSONField(_('tags'), default=list, blank=True)

    # SEO
    meta_title = models.CharField(_('meta title'), max_length=255, blank=True)
    meta_description = models.TextField(_('meta description'), blank=True)

    # Stats
    view_count = models.PositiveIntegerField(_('view count'), default=0)

    history = HistoricalRecords()

    class Meta:
        verbose_name = _('wiki page')
        verbose_name_plural = _('wiki pages')
        ordering = ['project', 'parent', 'order', 'title']
        unique_together = [['slug', 'project']]
        indexes = [
            models.Index(fields=['project', 'status']),
            models.Index(fields=['project', 'parent']),
        ]

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        from django.urls import reverse
        return reverse('documents:wiki_detail', kwargs={'project_pk': self.project.pk, 'slug': self.slug})

    def get_full_path(self):
        """Get full wiki path."""
        if self.parent:
            return f'{self.parent.get_full_path()} / {self.title}'
        return self.title


class WikiPageVersion(TimeStampedUUIDModel, OwnedModel):
    """Wiki page version history."""

    page = models.ForeignKey(
        WikiPage,
        on_delete=models.CASCADE,
        related_name='versions',
    )
    version = models.PositiveIntegerField(_('version'))
    title = models.CharField(_('title'), max_length=255)
    content = models.TextField(_('content'))
    content_html = models.TextField(_('content HTML'), blank=True)
    change_summary = models.TextField(_('change summary'), blank=True)

    class Meta:
        verbose_name = _('wiki page version')
        verbose_name_plural = _('wiki page versions')
        ordering = ['page', '-version']
        unique_together = [['page', 'version']]

    def __str__(self):
        return f'{self.page.title} v{self.version}'


class DocumentLock(TimeStampedUUIDModel):
    """Document lock for collaborative editing."""

    document = models.OneToOneField(
        Document,
        on_delete=models.CASCADE,
        related_name='lock',
    )
    wiki_page = models.OneToOneField(
        WikiPage,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='lock',
    )
    locked_by = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='document_locks',
    )
    locked_at = models.DateTimeField(_('locked at'), auto_now_add=True)
    expires_at = models.DateTimeField(_('expires at'))

    class Meta:
        verbose_name = _('document lock')
        verbose_name_plural = _('document locks')

    def __str__(self):
        obj = self.document or self.wiki_page
        return f'{obj} locked by {self.locked_by}'

    def is_expired(self):
        return timezone.now() > self.expires_at


class DocumentComment(TimeStampedUUIDModel, OwnedModel):
    """Comment on document/wiki."""

    document = models.ForeignKey(
        Document,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='document_comments',
    )
    wiki_page = models.ForeignKey(
        WikiPage,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='wiki_comments',
    )

    content = models.TextField(_('content'))
    content_html = models.TextField(_('content HTML'), blank=True)

    # Thread support
    parent = models.ForeignKey(
        'self',
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='replies',
    )

    # Mentions
    mentions = models.ManyToManyField(User, related_name='document_mentions', blank=True)

    # Resolution
    resolved = models.BooleanField(_('resolved'), default=False)
    resolved_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='resolved_document_comments',
    )
    resolved_at = models.DateTimeField(_('resolved at'), null=True, blank=True)

    class Meta:
        verbose_name = _('document comment')
        verbose_name_plural = _('document comments')
        ordering = ['created']

    def __str__(self):
        obj = self.document or self.wiki_page
        return f'Comment on {obj} by {self.created_by}'


# Import at bottom
from django.db import models