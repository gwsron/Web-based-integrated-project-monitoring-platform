"""
Core models for Project Monitoring Platform.
Abstract base models used across all apps.
"""
import uuid
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from model_utils.models import TimeStampedModel
from simple_history.models import HistoricalRecords


class UUIDModel(models.Model):
    """Abstract model with UUID primary key."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    class Meta:
        abstract = True


class TimeStampedUUIDModel(UUIDModel, TimeStampedModel):
    """Abstract model with UUID PK and created/modified timestamps."""
    history = HistoricalRecords(
        inherit=True,
        excluded_fields=['created', 'modified'],
    )

    class Meta:
        abstract = True
        ordering = ['-created']


class SoftDeleteManager(models.Manager):
    """Manager that filters out soft-deleted objects."""
    def get_queryset(self):
        return super().get_queryset().filter(deleted_at__isnull=True)

    def all_with_deleted(self):
        return super().get_queryset()

    def deleted_only(self):
        return super().get_queryset().filter(deleted_at__isnull=False)


class SoftDeleteModel(models.Model):
    """Abstract model with soft delete capability."""
    deleted_at = models.DateTimeField(_('deleted at'), null=True, blank=True, db_index=True)
    deleted_by = models.ForeignKey(
        'accounts.User',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='%(class)s_deleted',
        verbose_name=_('deleted by'),
    )

    objects = SoftDeleteManager()
    all_objects = models.Manager()

    class Meta:
        abstract = True

    def delete(self, using=None, keep_parents=False, user=None):
        """Soft delete the object."""
        self.deleted_at = timezone.now()
        self.deleted_by = user
        self.save(update_fields=['deleted_at', 'deleted_by'])

    def hard_delete(self, using=None, keep_parents=False):
        """Permanently delete the object."""
        super().delete(using=using, keep_parents=keep_parents)

    def restore(self):
        """Restore a soft-deleted object."""
        self.deleted_at = None
        self.deleted_by = None
        self.save(update_fields=['deleted_at', 'deleted_by'])

    @property
    def is_deleted(self):
        return self.deleted_at is not None


class OwnedModel(models.Model):
    """Abstract model with ownership tracking."""
    created_by = models.ForeignKey(
        'accounts.User',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='%(class)s_created',
        verbose_name=_('created by'),
    )
    updated_by = models.ForeignKey(
        'accounts.User',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='%(class)s_updated',
        verbose_name=_('updated by'),
    )

    class Meta:
        abstract = True


class OrganizationMixin(models.Model):
    """Mixin to add organization scoping to models."""
    organization = models.ForeignKey(
        'accounts.Organization',
        on_delete=models.CASCADE,
        related_name='%(class)s_set',
        verbose_name=_('organization'),
    )

    class Meta:
        abstract = True


class ProjectMixin(models.Model):
    """Mixin to add project scoping to models."""
    project = models.ForeignKey(
        'projects.Project',
        on_delete=models.CASCADE,
        related_name='%(class)s_set',
        verbose_name=_('project'),
    )

    class Meta:
        abstract = True


class OrderedModel(models.Model):
    """Abstract model with ordering support."""
    order = models.PositiveIntegerField(_('order'), default=0, db_index=True)

    class Meta:
        abstract = True
        ordering = ['order']


class NamedModel(models.Model):
    """Abstract model with name and slug."""
    name = models.CharField(_('name'), max_length=255)
    slug = models.SlugField(_('slug'), max_length=255, unique=True)
    description = models.TextField(_('description'), blank=True)

    class Meta:
        abstract = True
        ordering = ['name']

    def __str__(self):
        return self.name


class NamedUUIDModel(UUIDModel, NamedModel):
    """Named model with UUID primary key."""
    class Meta(NamedModel.Meta):
        abstract = True


class StatusModel(models.Model):
    """Abstract model with status field."""
    class Status(models.TextChoices):
        DRAFT = 'draft', _('Draft')
        ACTIVE = 'active', _('Active')
        ON_HOLD = 'on_hold', _('On Hold')
        COMPLETED = 'completed', _('Completed')
        CANCELLED = 'cancelled', _('Cancelled')
        ARCHIVED = 'archived', _('Archived')

    status = models.CharField(
        _('status'),
        max_length=20,
        choices=Status.choices,
        default=Status.DRAFT,
        db_index=True,
    )

    class Meta:
        abstract = True


class PriorityModel(models.Model):
    """Abstract model with priority field."""
    class Priority(models.IntegerChoices):
        LOWEST = 0, _('Lowest')
        LOW = 1, _('Low')
        MEDIUM = 2, _('Medium')
        HIGH = 3, _('High')
        HIGHEST = 4, _('Highest')
        CRITICAL = 5, _('Critical')

    priority = models.IntegerField(
        _('priority'),
        choices=Priority.choices,
        default=Priority.MEDIUM,
        db_index=True,
    )

    class Meta:
        abstract = True


class BaseModel(TimeStampedUUIDModel, SoftDeleteModel, OwnedModel):
    """Base model combining all common fields."""
    class Meta:
        abstract = True


class OrganizationBaseModel(BaseModel, OrganizationMixin):
    """Base model for organization-scoped entities."""
    class Meta:
        abstract = True


class ProjectBaseModel(BaseModel, ProjectMixin):
    """Base model for project-scoped entities."""
    class Meta:
        abstract = True


# Utility models
class Tag(models.Model):
    """Generic tag model."""
    name = models.CharField(_('name'), max_length=50, unique=True)
    slug = models.SlugField(_('slug'), max_length=50, unique=True)
    color = models.CharField(_('color'), max_length=7, default='#6366f1')
    organization = models.ForeignKey(
        'accounts.Organization',
        on_delete=models.CASCADE,
        related_name='tags',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['name']
        unique_together = [['slug', 'organization']]

    def __str__(self):
        return self.name


class CustomField(models.Model):
    """Dynamic custom fields for entities."""
    class FieldType(models.TextChoices):
        TEXT = 'text', _('Text')
        TEXTAREA = 'textarea', _('Text Area')
        NUMBER = 'number', _('Number')
        DECIMAL = 'decimal', _('Decimal')
        BOOLEAN = 'boolean', _('Boolean')
        DATE = 'date', _('Date')
        DATETIME = 'datetime', _('Date Time')
        SELECT = 'select', _('Select')
        MULTISELECT = 'multiselect', _('Multi Select')
        USER = 'user', _('User')
        URL = 'url', _('URL')

    name = models.CharField(_('name'), max_length=100)
    slug = models.SlugField(_('slug'), max_length=100)
    field_type = models.CharField(_('type'), max_length=20, choices=FieldType.choices)
    organization = models.ForeignKey(
        'accounts.Organization',
        on_delete=models.CASCADE,
        related_name='custom_fields',
    )
    content_type = models.ForeignKey(
        'contenttypes.ContentType',
        on_delete=models.CASCADE,
        limit_choices_to={'app_label__in': ['projects', 'agile', 'resources', 'finance', 'documents', 'risks']},
    )
    is_required = models.BooleanField(_('required'), default=False)
    default_value = models.JSONField(_('default value'), default=dict, blank=True)
    options = models.JSONField(_('options'), default=list, blank=True, help_text='For select/multiselect fields')
    help_text = models.TextField(_('help text'), blank=True)
    order = models.PositiveIntegerField(_('order'), default=0)
    is_active = models.BooleanField(_('active'), default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['order', 'name']
        unique_together = [['slug', 'content_type', 'organization']]

    def __str__(self):
        return f'{self.content_type.model} - {self.name}'


class CustomFieldValue(models.Model):
    """Value for a custom field on an object."""
    field = models.ForeignKey(
        CustomField,
        on_delete=models.CASCADE,
        related_name='values',
    )
    object_id = models.UUIDField(db_index=True)
    value = models.JSONField(_('value'), default=dict)

    class Meta:
        unique_together = [['field', 'object_id']]

    def __str__(self):
        return f'{self.field.name}: {self.value}'


# Manager for custom fields
class CustomFieldManager(models.Manager):
    def get_for_object(self, obj):
        """Get all custom field values for an object."""
        ct = ContentType.objects.get_for_model(obj)
        fields = CustomField.objects.filter(content_type=ct, is_active=True)
        values = self.filter(field__in=fields, object_id=obj.id).select_related('field')
        return {v.field.slug: v.value for v in values}

    def set_for_object(self, obj, data, user=None):
        """Set custom field values for an object."""
        ct = ContentType.objects.get_for_model(obj)
        fields = {f.slug: f for f in CustomField.objects.filter(content_type=ct, is_active=True)}

        for slug, value in data.items():
            if slug in fields:
                field = fields[slug]
                self.update_or_create(
                    field=field,
                    object_id=obj.id,
                    defaults={'value': value},
                )