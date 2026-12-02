"""
Risk models for Project Monitoring Platform.
Risk, Issue, Mitigation, RAID Log, etc.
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
    ProjectMixin, BaseModel, ProjectBaseModel, OrganizationMixin,
    PriorityModel, StatusModel
)
from projects.models import Project, Task
from accounts.models import User, Organization


class RiskCategory(TimeStampedUUIDModel, OrganizationMixin, OrderedModel):
    """Risk category."""

    name = models.CharField(_('name'), max_length=100)
    code = models.CharField(_('code'), max_length=20)
    description = models.TextField(_('description'), blank=True)
    color = models.CharField(_('color'), max_length=7, default='#ef4444')
    is_active = models.BooleanField(_('active'), default=True)

    class Meta:
        verbose_name = _('risk category')
        verbose_name_plural = _('risk categories')
        ordering = ['organization', 'order', 'name']
        unique_together = [['code', 'organization']]

    def __str__(self):
        return self.name


class Risk(TimeStampedUUIDModel, SoftDeleteModel, OwnedModel, ProjectMixin, PriorityModel, StatusModel):
    """Risk model."""

    class Status(models.TextChoices):
        IDENTIFIED = 'identified', _('Identified')
        ASSESSED = 'assessed', _('Assessed')
        MITIGATING = 'mitigating', _('Mitigating')
        MONITORING = 'monitoring', _('Monitoring')
        CLOSED = 'closed', _('Closed')
        ACCEPTED = 'accepted', _('Accepted')
        TRANSFERRED = 'transferred', _('Transferred')

    class Impact(models.IntegerChoices):
        INSIGNIFICANT = 1, _('Insignificant')
        MINOR = 2, _('Minor')
        MODERATE = 3, _('Moderate')
        MAJOR = 4, _('Major')
        CATASTROPHIC = 5, _('Catastrophic')

    class Likelihood(models.IntegerChoices):
        RARE = 1, _('Rare')
        UNLIKELY = 2, _('Unlikely')
        POSSIBLE = 3, _('Possible')
        LIKELY = 4, _('Likely')
        ALMOST_CERTAIN = 5, _('Almost Certain')

    # Basic info
    title = models.CharField(_('title'), max_length=255)
    description = models.TextField(_('description'), blank=True)
    category = models.ForeignKey(
        RiskCategory,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='risks',
    )

    # Risk Assessment
    impact = models.IntegerField(_('impact'), choices=Impact.choices, default=Impact.MODERATE)
    likelihood = models.IntegerField(_('likelihood'), choices=Likelihood.choices, default=Likelihood.POSSIBLE)
    risk_score = models.IntegerField(_('risk score'), default=0, help_text='Impact × Likelihood (1-25)')

    # Status
    status = models.CharField(
        _('status'),
        max_length=20,
        choices=Status.choices,
        default=Status.IDENTIFIED,
        db_index=True,
    )

    # Ownership
    owner = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='owned_risks',
    )

    # Dates
    identified_date = models.DateField(_('identified date'), default=timezone.now)
    target_resolution_date = models.DateField(_('target resolution date'), null=True, blank=True)
    actual_resolution_date = models.DateField(_('actual resolution date'), null=True, blank=True)

    # Financial impact
    financial_impact = models.DecimalField(_('financial impact'), max_digits=15, decimal_places=2, default=0)
    currency = models.CharField(_('currency'), max_length=3, default='USD')

    # Related objects
    related_tasks = models.ManyToManyField(Task, related_name='risks', blank=True)
    related_risks = models.ManyToManyField('self', symmetrical=False, related_name='related_to_risks', blank=True)

    # Tags
    tags = models.JSONField(_('tags'), default=list, blank=True)

    history = HistoricalRecords()

    class Meta:
        verbose_name = _('risk')
        verbose_name_plural = _('risks')
        ordering = ['project', '-risk_score', '-priority', 'title']
        indexes = [
            models.Index(fields=['project', 'status']),
            models.Index(fields=['project', 'owner']),
            models.Index(fields=['risk_score']),
        ]

    def __str__(self):
        return f'{self.project.key if self.project else "Global"} - {self.title}'

    def save(self, *args, **kwargs):
        self.risk_score = self.impact * self.likelihood
        super().save(*args, **kwargs)

    @property
    def risk_level(self):
        """Get risk level based on score."""
        if self.risk_score >= 20:
            return 'Critical'
        elif self.risk_score >= 15:
            return 'High'
        elif self.risk_score >= 10:
            return 'Medium'
        elif self.risk_score >= 5:
            return 'Low'
        return 'Very Low'

    @property
    def is_overdue(self):
        if self.target_resolution_date and self.status not in [self.Status.CLOSED, self.Status.ACCEPTED]:
            return self.target_resolution_date < timezone.now().date()
        return False


class RiskMitigation(TimeStampedUUIDModel, OwnedModel, ProjectMixin):
    """Risk mitigation action."""

    class Status(models.TextChoices):
        PLANNED = 'planned', _('Planned')
        IN_PROGRESS = 'in_progress', _('In Progress')
        COMPLETED = 'completed', _('Completed')
        CANCELLED = 'cancelled', _('Cancelled')

    risk = models.ForeignKey(
        Risk,
        on_delete=models.CASCADE,
        related_name='mitigations',
    )

    # Action details
    title = models.CharField(_('title'), max_length=255)
    description = models.TextField(_('description'), blank=True)
    action_type = models.CharField(
        _('action type'),
        max_length=20,
        choices=[
            ('avoid', _('Avoid')),
            ('mitigate', _('Mitigate')),
            ('transfer', _('Transfer')),
            ('accept', _('Accept')),
        ],
        default='mitigate',
    )

    # Status
    status = models.CharField(
        _('status'),
        max_length=20,
        choices=Status.choices,
        default=Status.PLANNED,
        db_index=True,
    )

    # Ownership
    owner = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='risk_mitigations',
    )

    # Dates
    planned_start = models.DateField(_('planned start'), null=True, blank=True)
    planned_end = models.DateField(_('planned end'), null=True, blank=True)
    actual_start = models.DateField(_('actual start'), null=True, blank=True)
    actual_end = models.DateField(_('actual end'), null=True, blank=True)

    # Effectiveness
    effectiveness = models.PositiveIntegerField(_('effectiveness %'), default=0, help_text='Estimated reduction in risk score %')

    # Cost
    estimated_cost = models.DecimalField(_('estimated cost'), max_digits=15, decimal_places=2, default=0)
    actual_cost = models.DecimalField(_('actual cost'), max_digits=15, decimal_places=2, default=0)
    currency = models.CharField(_('currency'), max_length=3, default='USD')

    # Related
    related_task = models.ForeignKey(
        Task,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='risk_mitigations',
    )

    history = HistoricalRecords()

    class Meta:
        verbose_name = _('risk mitigation')
        verbose_name_plural = _('risk mitigations')
        ordering = ['risk', '-created']

    def __str__(self):
        return f'{self.risk.title} - {self.title}'


class Issue(TimeStampedUUIDModel, SoftDeleteModel, OwnedModel, ProjectMixin, PriorityModel, StatusModel):
    """Issue model."""

    class Status(models.TextChoices):
        OPEN = 'open', _('Open')
        IN_PROGRESS = 'in_progress', _('In Progress')
        IN_REVIEW = 'in_review', _('In Review')
        RESOLVED = 'resolved', _('Resolved')
        CLOSED = 'closed', _('Closed')
        REOPENED = 'reopened', _('Reopened')
        ESCALATED = 'escalated', _('Escalated')

    class Severity(models.TextChoices):
        LOW = 'low', _('Low')
        MEDIUM = 'medium', _('Medium')
        HIGH = 'high', _('High')
        CRITICAL = 'critical', _('Critical')
        BLOCKER = 'blocker', _('Blocker')

    class Type(models.TextChoices):
        BUG = 'bug', _('Bug')
        DEFECT = 'defect', _('Defect')
        INCIDENT = 'incident', _('Incident')
        PROBLEM = 'problem', _('Problem')
        CHANGE_REQUEST = 'change_request', _('Change Request')
        IMPEDIMENT = 'impediment', _('Impediment')
        DEPENDENCY = 'dependency', _('Dependency')
        OTHER = 'other', _('Other')

    # Basic info
    title = models.CharField(_('title'), max_length=255)
    description = models.TextField(_('description'), blank=True)
    issue_type = models.CharField(_('type'), max_length=20, choices=Type.choices, default=Type.IMPEDIMENT)
    severity = models.CharField(_('severity'), max_length=20, choices=Severity.choices, default=Severity.MEDIUM)

    # Status
    status = models.CharField(
        _('status'),
        max_length=20,
        choices=Status.choices,
        default=Status.OPEN,
        db_index=True,
    )

    # Ownership
    assignee = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='assigned_issues',
    )
    reporter = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='reported_issues',
    )

    # Root cause
    root_cause = models.TextField(_('root cause'), blank=True)
    root_cause_analysis = models.TextField(_('root cause analysis'), blank=True)

    # Resolution
    resolution = models.TextField(_('resolution'), blank=True)
    resolution_type = models.CharField(
        _('resolution type'),
        max_length=20,
        choices=[
            ('fixed', _('Fixed')),
            ('workaround', _('Workaround')),
            ('wont_fix', _('Won\'t Fix')),
            ('duplicate', _('Duplicate')),
            ('cannot_reproduce', _('Cannot Reproduce')),
        ],
        blank=True,
    )

    # Dates
    reported_date = models.DateTimeField(_('reported date'), default=timezone.now)
    target_resolution_date = models.DateTimeField(_('target resolution date'), null=True, blank=True)
    resolved_date = models.DateTimeField(_('resolved date'), null=True, blank=True)
    closed_date = models.DateTimeField(_('closed date'), null=True, blank=True)

    # Escalation
    escalated = models.BooleanField(_('escalated'), default=False)
    escalated_at = models.DateTimeField(_('escalated at'), null=True, blank=True)
    escalated_to = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='escalated_issues',
    )

    # Related objects
    related_tasks = models.ManyToManyField(Task, related_name='issues', blank=True)
    related_risks = models.ManyToManyField(Risk, related_name='issues', blank=True)
    blocked_tasks = models.ManyToManyField(Task, related_name='blocking_issues', blank=True)

    # Tags
    tags = models.JSONField(_('tags'), default=list, blank=True)

    history = HistoricalRecords()

    class Meta:
        verbose_name = _('issue')
        verbose_name_plural = _('issues')
        ordering = ['project', '-severity', '-priority', '-reported_date']
        indexes = [
            models.Index(fields=['project', 'status']),
            models.Index(fields=['project', 'assignee']),
            models.Index(fields=['project', 'severity']),
            models.Index(fields=['escalated']),
        ]

    def __str__(self):
        return f'{self.project.key if self.project else "Global"} - {self.title}'

    @property
    def is_overdue(self):
        if self.target_resolution_date and self.status not in [self.Status.RESOLVED, self.Status.CLOSED]:
            return self.target_resolution_date < timezone.now()
        return False

    @property
    def time_to_resolve(self):
        if self.resolved_date:
            return self.resolved_date - self.reported_date
        return None


class RAIDLog(TimeStampedUUIDModel, ProjectMixin):
    """RAID Log (Risks, Assumptions, Issues, Dependencies)."""

    class EntryType(models.TextChoices):
        RISK = 'risk', _('Risk')
        ASSUMPTION = 'assumption', _('Assumption')
        ISSUE = 'issue', _('Issue')
        DEPENDENCY = 'dependency', _('Dependency')

    class Status(models.TextChoices):
        OPEN = 'open', _('Open')
        IN_PROGRESS = 'in_progress', _('In Progress')
        RESOLVED = 'resolved', _('Resolved')
        CLOSED = 'closed', _('Closed')

    entry_type = models.CharField(_('type'), max_length=20, choices=EntryType.choices)
    title = models.CharField(_('title'), max_length=255)
    description = models.TextField(_('description'), blank=True)

    # For risks
    impact = models.IntegerField(_('impact'), choices=Risk.Impact.choices, null=True, blank=True)
    likelihood = models.IntegerField(_('likelihood'), choices=Risk.Likelihood.choices, null=True, blank=True)
    risk_score = models.IntegerField(_('risk score'), default=0)

    # For issues
    severity = models.CharField(_('severity'), max_length=20, choices=Issue.Severity.choices, blank=True)

    # Common fields
    status = models.CharField(_('status'), max_length=20, choices=Status.choices, default=Status.OPEN)
    priority = models.IntegerField(_('priority'), default=0)

    # Ownership
    owner = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='raid_entries',
    )

    # Dates
    identified_date = models.DateField(_('identified date'), default=timezone.now)
    target_date = models.DateField(_('target date'), null=True, blank=True)
    resolved_date = models.DateField(_('resolved date'), null=True, blank=True)

    # Links
    related_risk = models.ForeignKey(
        Risk,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='raid_entries',
    )
    related_issue = models.ForeignKey(
        Issue,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='raid_entries',
    )
    related_task = models.ForeignKey(
        Task,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='raid_entries',
    )

    # Assumptions
    assumption_details = models.TextField(_('assumption details'), blank=True)
    validation_method = models.TextField(_('validation method'), blank=True)
    validation_result = models.TextField(_('validation result'), blank=True)

    # Dependencies
    dependency_type = models.CharField(
        _('dependency type'),
        max_length=20,
        choices=[
            ('internal', _('Internal')),
            ('external', _('External')),
            ('vendor', _('Vendor')),
            ('regulatory', _('Regulatory')),
        ],
        blank=True,
    )
    depends_on = models.CharField(_('depends on'), max_length=255, blank=True)
    dependency_owner = models.CharField(_('dependency owner'), max_length=255, blank=True)

    history = HistoricalRecords()

    class Meta:
        verbose_name = _('RAID log entry')
        verbose_name_plural = _('RAID log entries')
        ordering = ['project', '-priority', 'entry_type', 'title']
        indexes = [
            models.Index(fields=['project', 'entry_type']),
            models.Index(fields=['project', 'status']),
            models.Index(fields=['project', 'owner']),
        ]

    def __str__(self):
        return f'{self.project.key} - {self.get_entry_type_display()}: {self.title}'

    def save(self, *args, **kwargs):
        if self.entry_type == self.EntryType.RISK and self.impact and self.likelihood:
            self.risk_score = self.impact * self.likelihood
        super().save(*args, **kwargs)


class RiskAssessment(TimeStampedUUIDModel, ProjectMixin):
    """Risk assessment session."""

    name = models.CharField(_('name'), max_length=255)
    description = models.TextField(_('description'), blank=True)

    # Participants
    participants = models.ManyToManyField(User, related_name='risk_assessments', blank=True)
    facilitator = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='facilitated_assessments',
    )

    # Dates
    assessment_date = models.DateField(_('assessment date'))
    completed_at = models.DateTimeField(_('completed at'), null=True, blank=True)

    # Results
    total_risks = models.PositiveIntegerField(_('total risks'), default=0)
    high_risks = models.PositiveIntegerField(_('high risks'), default=0)
    medium_risks = models.PositiveIntegerField(_('medium risks'), default=0)
    low_risks = models.PositiveIntegerField(_('low risks'), default=0)

    # Report
    report = models.TextField(_('report'), blank=True)
    report_file = models.FileField(_('report file'), upload_to='risk_assessments/', blank=True, null=True)

    class Meta:
        verbose_name = _('risk assessment')
        verbose_name_plural = _('risk assessments')
        ordering = ['project', '-assessment_date']

    def __str__(self):
        return f'{self.project.key} - {self.name}'


class RiskRegister(TimeStampedUUIDModel, ProjectMixin):
    """Risk register view configuration."""

    name = models.CharField(_('name'), max_length=255)
    description = models.TextField(_('description'), blank=True)

    # Filters
    filter_status = models.JSONField(_('filter status'), default=list)
    filter_category = models.JSONField(_('filter category'), default=list)
    filter_owner = models.JSONField(_('filter owner'), default=list)
    filter_risk_level = models.JSONField(_('filter risk level'), default=list)

    # Columns
    columns = models.JSONField(_('columns'), default=list)
    sort_by = models.CharField(_('sort by'), max_length=50, default='risk_score')
    sort_order = models.CharField(_('sort order'), max_length=10, choices=[('asc', 'Ascending'), ('desc', 'Descending')], default='desc')

    # Grouping
    group_by = models.CharField(_('group by'), max_length=50, blank=True)

    is_default = models.BooleanField(_('default'), default=False)

    class Meta:
        verbose_name = _('risk register')
        verbose_name_plural = _('risk registers')
        ordering = ['project', 'name']

    def __str__(self):
        return f'{self.project.key} - {self.name}'