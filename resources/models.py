"""
Resource models for Project Monitoring Platform.
Capacity, Allocation, Timesheet, Holiday, etc.
"""
import uuid
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from django.conf import settings
from model_utils.models import TimeStampedModel
from simple_history.models import HistoricalRecords
from core.models import (
    UUIDModel, TimeStampedUUIDModel, SoftDeleteModel, OwnedModel,
    ProjectMixin, OrderedModel, BaseModel, ProjectBaseModel, OrganizationMixin
)
from projects.models import Project, Task
from accounts.models import User, Organization, Team


class Resource(TimeStampedUUIDModel, OrganizationMixin, OwnedModel):
    """Resource (person, equipment, etc.)."""

    class Type(models.TextChoices):
        PERSON = 'person', _('Person')
        EQUIPMENT = 'equipment', _('Equipment')
        ROOM = 'room', _('Room')
        LICENSE = 'license', _('License')
        BUDGET = 'budget', _('Budget')

    name = models.CharField(_('name'), max_length=255)
    resource_type = models.CharField(_('type'), max_length=20, choices=Type.choices, default=Type.PERSON)
    description = models.TextField(_('description'), blank=True)

    # For person resources
    user = models.OneToOneField(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='resource',
    )
    email = models.EmailField(_('email'), blank=True)
    role = models.CharField(_('role'), max_length=100, blank=True)
    department = models.CharField(_('department'), max_length=100, blank=True)
    manager = models.ForeignKey(
        'self',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='direct_reports',
        limit_choices_to={'resource_type': Type.PERSON},
    )

    # Capacity
    default_capacity_hours = models.DecimalField(_('default capacity (hours/week)'), max_digits=5, decimal_places=1, default=40.0)
    cost_per_hour = models.DecimalField(_('cost per hour'), max_digits=10, decimal_places=2, default=0)
    billable = models.BooleanField(_('billable'), default=True)

    # Availability
    is_active = models.BooleanField(_('active'), default=True)
    start_date = models.DateField(_('start date'), null=True, blank=True)
    end_date = models.DateField(_('end date'), null=True, blank=True)

    # Skills
    skills = models.JSONField(_('skills'), default=list, blank=True)

    history = HistoricalRecords()

    class Meta:
        verbose_name = _('resource')
        verbose_name_plural = _('resources')
        ordering = ['organization', 'name']
        indexes = [
            models.Index(fields=['organization', 'resource_type', 'is_active']),
            models.Index(fields=['user']),
        ]

    def __str__(self):
        return f'{self.name} ({self.get_resource_type_display()})'

    @property
    def is_available(self):
        today = timezone.now().date()
        if self.start_date and self.start_date > today:
            return False
        if self.end_date and self.end_date < today:
            return False
        return self.is_active


class Capacity(TimeStampedUUIDModel, OrganizationMixin, OwnedModel):
    """Resource capacity for a time period."""

    resource = models.ForeignKey(
        Resource,
        on_delete=models.CASCADE,
        related_name='capacities',
    )

    # Period
    start_date = models.DateField(_('start date'))
    end_date = models.DateField(_('end date'))

    # Capacity
    hours_per_week = models.DecimalField(_('hours per week'), max_digits=5, decimal_places=1)
    hours_per_day = models.JSONField(_('hours per day'), default=dict, help_text='{0: 8, 1: 8, ...} for Mon-Sun')

    # Exceptions
    exceptions = models.JSONField(_('exceptions'), default=list, help_text='List of {date: hours} overrides')

    class Meta:
        verbose_name = _('capacity')
        verbose_name_plural = _('capacities')
        ordering = ['resource', '-start_date']
        unique_together = [['resource', 'start_date', 'end_date']]
        indexes = [
            models.Index(fields=['resource', 'start_date', 'end_date']),
        ]

    def __str__(self):
        return f'{self.resource.name}: {self.start_date} - {self.end_date}'

    def get_capacity_for_date(self, date):
        """Get capacity hours for a specific date."""
        # Check exceptions
        for exc in self.exceptions:
            if exc.get('date') == date.isoformat():
                return exc.get('hours', 0)

        # Check day of week
        weekday = date.weekday()  # 0=Monday
        return self.hours_per_day.get(str(weekday), self.hours_per_week / 5)

    def get_total_capacity(self):
        """Get total capacity hours for the period."""
        total = 0
        current = self.start_date
        while current <= self.end_date:
            total += float(self.get_capacity_for_date(current))
            current += timezone.timedelta(days=1)
        return total


class Allocation(TimeStampedUUIDModel, SoftDeleteModel, OwnedModel, ProjectMixin):
    """Resource allocation to project."""

    resource = models.ForeignKey(
        Resource,
        on_delete=models.CASCADE,
        related_name='allocations',
    )

    # Allocation details
    allocation_percentage = models.DecimalField(_('allocation %'), max_digits=5, decimal_places=2, default=100)
    hours_per_week = models.DecimalField(_('hours per week'), max_digits=5, decimal_places=1, null=True, blank=True)

    # Period
    start_date = models.DateField(_('start date'))
    end_date = models.DateField(_('end date'))

    # Role in project
    role = models.CharField(_('role'), max_length=100, blank=True)
    notes = models.TextField(_('notes'), blank=True)

    # Status
    class Status(models.TextChoices):
        REQUESTED = 'requested', _('Requested')
        APPROVED = 'approved', _('Approved')
        REJECTED = 'rejected', _('Rejected')
        ACTIVE = 'active', _('Active')
        COMPLETED = 'completed', _('Completed')

    status = models.CharField(_('status'), max_length=20, choices=Status.choices, default=Status.REQUESTED, db_index=True)

    # Approval
    requested_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='requested_allocations',
    )
    approved_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='approved_allocations',
    )
    approved_at = models.DateTimeField(_('approved at'), null=True, blank=True)

    history = HistoricalRecords()

    class Meta:
        verbose_name = _('allocation')
        verbose_name_plural = _('allocations')
        ordering = ['project', 'resource', '-start_date']
        indexes = [
            models.Index(fields=['project', 'resource', 'status']),
            models.Index(fields=['resource', 'start_date', 'end_date']),
            models.Index(fields=['status']),
        ]

    def __str__(self):
        return f'{self.resource.name} -> {self.project.key} ({self.allocation_percentage}%)'

    @property
    def is_active_now(self):
        today = timezone.now().date()
        return self.status == self.Status.ACTIVE and self.start_date <= today <= self.end_date

    def get_allocated_hours(self, start_date, end_date):
        """Get allocated hours for a date range."""
        if self.hours_per_week:
            weeks = (end_date - start_date).days / 7
            return float(self.hours_per_week) * weeks
        return 0


class Timesheet(TimeStampedUUIDModel, SoftDeleteModel, OwnedModel, ProjectMixin):
    """Timesheet for a period."""

    class Status(models.TextChoices):
        DRAFT = 'draft', _('Draft')
        SUBMITTED = 'submitted', _('Submitted')
        APPROVED = 'approved', _('Approved')
        REJECTED = 'rejected', _('Rejected')

    resource = models.ForeignKey(
        Resource,
        on_delete=models.CASCADE,
        related_name='timesheets',
    )

    # Period
    period_start = models.DateField(_('period start'))
    period_end = models.DateField(_('period end'))

    # Status
    status = models.CharField(_('status'), max_length=20, choices=Status.choices, default=Status.DRAFT, db_index=True)

    # Totals
    total_hours = models.DecimalField(_('total hours'), max_digits=6, decimal_places=1, default=0)
    billable_hours = models.DecimalField(_('billable hours'), max_digits=6, decimal_places=1, default=0)

    # Submission
    submitted_at = models.DateTimeField(_('submitted at'), null=True, blank=True)
    submitted_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='submitted_timesheets',
    )

    # Approval
    approved_at = models.DateTimeField(_('approved at'), null=True, blank=True)
    approved_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='approved_timesheets',
    )
    rejected_at = models.DateTimeField(_('rejected at'), null=True, blank=True)
    rejected_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='rejected_timesheets',
    )
    rejection_reason = models.TextField(_('rejection reason'), blank=True)

    history = HistoricalRecords()

    class Meta:
        verbose_name = _('timesheet')
        verbose_name_plural = _('timesheets')
        ordering = ['resource', '-period_start']
        unique_together = [['resource', 'period_start', 'period_end']]
        indexes = [
            models.Index(fields=['resource', 'period_start', 'period_end']),
            models.Index(fields=['project', 'status']),
            models.Index(fields=['status']),
        ]

    def __str__(self):
        return f'{self.resource.name}: {self.period_start} - {self.period_end}'

    def calculate_totals(self):
        """Recalculate totals from entries."""
        from django.db.models import Sum
        entries = self.entries.all()
        self.total_hours = entries.aggregate(total=Sum('hours'))['total'] or 0
        self.billable_hours = entries.filter(is_billable=True).aggregate(total=Sum('hours'))['total'] or 0
        self.save(update_fields=['total_hours', 'billable_hours', 'modified'])


class TimesheetEntry(TimeStampedUUIDModel, SoftDeleteModel, OwnedModel):
    """Individual timesheet entry."""

    timesheet = models.ForeignKey(
        Timesheet,
        on_delete=models.CASCADE,
        related_name='entries',
    )
    task = models.ForeignKey(
        Task,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='timesheet_entries',
    )
    allocation = models.ForeignKey(
        Allocation,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='timesheet_entries',
    )

    # Time
    date = models.DateField(_('date'), db_index=True)
    hours = models.DecimalField(_('hours'), max_digits=4, decimal_places=2)
    start_time = models.TimeField(_('start time'), null=True, blank=True)
    end_time = models.TimeField(_('end time'), null=True, blank=True)

    # Description
    description = models.TextField(_('description'), blank=True)

    # Billing
    is_billable = models.BooleanField(_('billable'), default=True)
    cost_rate = models.DecimalField(_('cost rate'), max_digits=10, decimal_places=2, null=True, blank=True)
    bill_rate = models.DecimalField(_('bill rate'), max_digits=10, decimal_places=2, null=True, blank=True)

    history = HistoricalRecords()

    class Meta:
        verbose_name = _('timesheet entry')
        verbose_name_plural = _('timesheet entries')
        ordering = ['timesheet', 'date', 'start_time']
        indexes = [
            models.Index(fields=['timesheet', 'date']),
            models.Index(fields=['task', 'date']),
            models.Index(fields=['date']),
        ]

    def __str__(self):
        return f'{self.timesheet.resource.name}: {self.date} - {self.hours}h'

    @property
    def cost_amount(self):
        if self.cost_rate:
            return float(self.hours) * float(self.cost_rate)
        return 0

    @property
    def bill_amount(self):
        if self.bill_rate:
            return float(self.hours) * float(self.bill_rate)
        return 0


class Holiday(TimeStampedUUIDModel, OrganizationMixin, OwnedModel):
    """Holiday/Time off."""

    class Type(models.TextChoices):
        PUBLIC_HOLIDAY = 'public_holiday', _('Public Holiday')
        VACATION = 'vacation', _('Vacation')
        SICK_LEAVE = 'sick_leave', _('Sick Leave')
        PERSONAL = 'personal', _('Personal Time')
        TRAINING = 'training', _('Training')
        OTHER = 'other', _('Other')

    name = models.CharField(_('name'), max_length=255)
    holiday_type = models.CharField(_('type'), max_length=20, choices=Type.choices, default=Type.PUBLIC_HOLIDAY)

    # Date range
    start_date = models.DateField(_('start date'))
    end_date = models.DateField(_('end date'))

    # Applicability
    is_global = models.BooleanField(_('global (all resources)'), default=False)
    resources = models.ManyToManyField(Resource, related_name='holidays', blank=True)
    teams = models.ManyToManyField(Team, related_name='holidays', blank=True)

    # Recurrence
    is_recurring = models.BooleanField(_('recurring'), default=False)
    recurrence_rule = models.CharField(_('recurrence rule'), max_length=100, blank=True, help_text='RRULE format')

    history = HistoricalRecords()

    class Meta:
        verbose_name = _('holiday')
        verbose_name_plural = _('holidays')
        ordering = ['organization', '-start_date']
        indexes = [
            models.Index(fields=['organization', 'start_date', 'end_date']),
        ]

    def __str__(self):
        return f'{self.name} ({self.start_date} - {self.end_date})'

    def applies_to_resource(self, resource):
        """Check if holiday applies to a resource."""
        if self.is_global:
            return True
        if self.resources.filter(id=resource.id).exists():
            return True
        if self.teams.filter(members=resource.user).exists():
            return True
        return False


class WorkLog(TimeStampedUUIDModel, SoftDeleteModel, OwnedModel, ProjectMixin):
    """Work log for time tracking without timesheet."""

    task = models.ForeignKey(
        Task,
        on_delete=models.CASCADE,
        related_name='work_logs',
    )
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='work_logs',
    )

    # Time
    date = models.DateField(_('date'), db_index=True)
    started_at = models.DateTimeField(_('started at'))
    stopped_at = models.DateTimeField(_('stopped at'), null=True, blank=True)
    duration = models.DurationField(_('duration'), null=True, blank=True)
    hours = models.DecimalField(_('hours'), max_digits=4, decimal_places=2, default=0)

    # Description
    description = models.TextField(_('description'), blank=True)

    # Billing
    is_billable = models.BooleanField(_('billable'), default=True)

    # Timer
    is_running = models.BooleanField(_('running'), default=False)

    history = HistoricalRecords()

    class Meta:
        verbose_name = _('work log')
        verbose_name_plural = _('work logs')
        ordering = ['-started_at']
        indexes = [
            models.Index(fields=['task', 'date']),
            models.Index(fields=['user', 'date']),
            models.Index(fields=['is_running']),
        ]

    def __str__(self):
        return f'{self.user} - {self.task.key} - {self.hours}h'

    def save(self, *args, **kwargs):
        if self.started_at and self.stopped_at:
            self.duration = self.stopped_at - self.started_at
            self.hours = round(self.duration.total_seconds() / 3600, 2)
        super().save(*args, **kwargs)

    def stop_timer(self):
        """Stop the running timer."""
        if self.is_running:
            self.stopped_at = timezone.now()
            self.is_running = False
            self.save(update_fields=['stopped_at', 'is_running', 'duration', 'hours', 'modified'])


class ResourceRequest(TimeStampedUUIDModel, SoftDeleteModel, OwnedModel, ProjectMixin):
    """Request for resource allocation."""

    class Status(models.TextChoices):
        DRAFT = 'draft', _('Draft')
        SUBMITTED = 'submitted', _('Submitted')
        APPROVED = 'approved', _('Approved')
        REJECTED = 'rejected', _('Rejected')
        FULFILLED = 'fulfilled', _('Fulfilled')
        CANCELLED = 'cancelled', _('Cancelled')

    # Request details
    resource_type = models.CharField(_('resource type'), max_length=20, choices=Resource.Type.choices)
    role = models.CharField(_('role'), max_length=100)
    skills_required = models.JSONField(_('skills required'), default=list, blank=True)

    # Quantity
    quantity = models.PositiveIntegerField(_('quantity'), default=1)
    hours_per_week = models.DecimalField(_('hours per week'), max_digits=5, decimal_places=1)

    # Period
    start_date = models.DateField(_('start date'))
    end_date = models.DateField(_('end date'))

    # Status
    status = models.CharField(_('status'), max_length=20, choices=Status.choices, default=Status.DRAFT, db_index=True)

    # Approval
    approved_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='approved_resource_requests',
    )
    approved_at = models.DateTimeField(_('approved at'), null=True, blank=True)

    # Fulfillment
    fulfilled_by = models.ForeignKey(
        Resource,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='fulfilled_requests',
    )

    history = HistoricalRecords()

    class Meta:
        verbose_name = _('resource request')
        verbose_name_plural = _('resource requests')
        ordering = ['project', '-created']
        indexes = [
            models.Index(fields=['project', 'status']),
            models.Index(fields=['status']),
        ]

    def __str__(self):
        return f'{self.project.key} - {self.role} ({self.quantity})'