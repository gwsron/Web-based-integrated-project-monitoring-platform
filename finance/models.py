"""
Finance models for Project Monitoring Platform.
Budget, Expense, Invoice, Cost Center, etc.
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
from accounts.models import User, Organization


class CostCenter(TimeStampedUUIDModel, OrganizationMixin, OwnedModel):
    """Cost center for financial tracking."""

    name = models.CharField(_('name'), max_length=255)
    code = models.CharField(_('code'), max_length=50, unique=True)
    description = models.TextField(_('description'), blank=True)
    parent = models.ForeignKey(
        'self',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='children',
    )
    manager = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='managed_cost_centers',
    )
    is_active = models.BooleanField(_('active'), default=True)

    history = HistoricalRecords()

    class Meta:
        verbose_name = _('cost center')
        verbose_name_plural = _('cost centers')
        ordering = ['organization', 'code']
        unique_together = [['code', 'organization']]

    def __str__(self):
        return f'{self.code} - {self.name}'


class Budget(TimeStampedUUIDModel, SoftDeleteModel, OwnedModel, ProjectMixin, StatusModel):
    """Project budget."""

    class Status(models.TextChoices):
        DRAFT = 'draft', _('Draft')
        PENDING_APPROVAL = 'pending_approval', _('Pending Approval')
        APPROVED = 'approved', _('Approved')
        ACTIVE = 'active', _('Active')
        CLOSED = 'closed', _('Closed')
        EXCEEDED = 'exceeded', _('Exceeded')

    class Type(models.TextChoices):
        TOTAL = 'total', _('Total Budget')
        CAPEX = 'capex', _('CapEx')
        OPEX = 'opex', _('OpEx')
        LABOR = 'labor', _('Labor')
        MATERIALS = 'materials', _('Materials')
        SERVICES = 'services', _('Services')
        TRAVEL = 'travel', _('Travel')
        CONTINGENCY = 'contingency', _('Contingency')

    name = models.CharField(_('name'), max_length=255)
    budget_type = models.CharField(_('type'), max_length=20, choices=Type.choices, default=Type.TOTAL)
    description = models.TextField(_('description'), blank=True)

    # Amounts
    planned_amount = models.DecimalField(_('planned amount'), max_digits=15, decimal_places=2, default=0)
    approved_amount = models.DecimalField(_('approved amount'), max_digits=15, decimal_places=2, default=0)
    committed_amount = models.DecimalField(_('committed amount'), max_digits=15, decimal_places=2, default=0)
    actual_amount = models.DecimalField(_('actual amount'), max_digits=15, decimal_places=2, default=0)

    # Period
    fiscal_year = models.PositiveIntegerField(_('fiscal year'))
    period_start = models.DateField(_('period start'))
    period_end = models.DateField(_('period end'))

    # Status
    status = models.CharField(
        _('status'),
        max_length=20,
        choices=Status.choices,
        default=Status.DRAFT,
        db_index=True,
    )

    # Cost center
    cost_center = models.ForeignKey(
        CostCenter,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='budgets',
    )

    # Approval
    approved_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='approved_budgets',
    )
    approved_at = models.DateTimeField(_('approved at'), null=True, blank=True)

    history = HistoricalRecords()

    class Meta:
        verbose_name = _('budget')
        verbose_name_plural = _('budgets')
        ordering = ['project', '-fiscal_year', 'name']
        indexes = [
            models.Index(fields=['project', 'status']),
            models.Index(fields=['project', 'fiscal_year']),
        ]

    def __str__(self):
        return f'{self.project.key} - {self.name} ({self.fiscal_year})'

    @property
    def variance(self):
        return self.actual_amount - self.approved_amount

    @property
    def variance_percentage(self):
        if self.approved_amount == 0:
            return 0
        return round((self.variance / self.approved_amount) * 100, 2)

    @property
    def burn_rate(self):
        if self.approved_amount == 0:
            return 0
        return round((self.actual_amount / self.approved_amount) * 100, 2)

    @property
    def remaining(self):
        return self.approved_amount - self.actual_amount


class BudgetLine(TimeStampedUUIDModel, OwnedModel):
    """Budget line item."""

    budget = models.ForeignKey(
        Budget,
        on_delete=models.CASCADE,
        related_name='lines',
    )

    # Line details
    name = models.CharField(_('name'), max_length=255)
    description = models.TextField(_('description'), blank=True)
    category = models.CharField(_('category'), max_length=100, blank=True)

    # Amounts
    planned_amount = models.DecimalField(_('planned amount'), max_digits=15, decimal_places=2, default=0)
    actual_amount = models.DecimalField(_('actual amount'), max_digits=15, decimal_places=2, default=0)

    # Tracking
    cost_center = models.ForeignKey(
        CostCenter,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='budget_lines',
    )

    history = HistoricalRecords()

    class Meta:
        verbose_name = _('budget line')
        verbose_name_plural = _('budget lines')
        ordering = ['budget', 'name']

    def __str__(self):
        return f'{self.budget.name} - {self.name}'

    @property
    def variance(self):
        return self.actual_amount - self.planned_amount


class ExpenseCategory(TimeStampedUUIDModel, OrganizationMixin, OrderedModel):
    """Expense category."""

    name = models.CharField(_('name'), max_length=100)
    code = models.CharField(_('code'), max_length=20)
    description = models.TextField(_('description'), blank=True)
    parent = models.ForeignKey(
        'self',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='children',
    )
    is_billable = models.BooleanField(_('billable by default'), default=False)
    requires_receipt = models.BooleanField(_('requires receipt'), default=True)
    is_active = models.BooleanField(_('active'), default=True)

    class Meta:
        verbose_name = _('expense category')
        verbose_name_plural = _('expense categories')
        ordering = ['organization', 'order', 'name']
        unique_together = [['code', 'organization']]

    def __str__(self):
        return self.name


class Expense(TimeStampedUUIDModel, SoftDeleteModel, OwnedModel, ProjectMixin, StatusModel):
    """Expense/Actual cost."""

    class Status(models.TextChoices):
        DRAFT = 'draft', _('Draft')
        SUBMITTED = 'submitted', _('Submitted')
        APPROVED = 'approved', _('Approved')
        REJECTED = 'rejected', _('Rejected')
        REIMBURSED = 'reimbursed', _('Reimbursed')
        PAID = 'paid', _('Paid')

    class Type(models.TextChoices):
        EXPENSE = 'expense', _('Expense')
        INCOME = 'income', _('Income')
        TRANSFER = 'transfer', _('Transfer')

    # Basic info
    title = models.CharField(_('title'), max_length=255)
    description = models.TextField(_('description'), blank=True)
    expense_type = models.CharField(_('type'), max_length=20, choices=Type.choices, default=Type.EXPENSE)

    # Categorization
    category = models.ForeignKey(
        ExpenseCategory,
        on_delete=models.PROTECT,
        related_name='expenses',
    )

    # Amount
    amount = models.DecimalField(_('amount'), max_digits=15, decimal_places=2)
    currency = models.CharField(_('currency'), max_length=3, default='USD')
    exchange_rate = models.DecimalField(_('exchange rate'), max_digits=10, decimal_places=6, default=1)
    amount_base = models.DecimalField(_('amount (base currency)'), max_digits=15, decimal_places=2, default=0)

    # Date
    expense_date = models.DateField(_('expense date'), db_index=True)

    # Related objects
    task = models.ForeignKey(
        Task,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='expenses',
    )
    budget_line = models.ForeignKey(
        BudgetLine,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='expenses',
    )
    cost_center = models.ForeignKey(
        CostCenter,
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name='expenses',
    )

    # Vendor
    vendor = models.CharField(_('vendor'), max_length=255, blank=True)
    invoice_number = models.CharField(_('invoice number'), max_length=100, blank=True)

    # Status
    status = models.CharField(
        _('status'),
        max_length=20,
        choices=Status.choices,
        default=Status.DRAFT,
        db_index=True,
    )

    # Receipt
    receipt = models.FileField(_('receipt'), upload_to='receipts/%Y/%m/', blank=True, null=True)
    receipt_required = models.BooleanField(_('receipt required'), default=True)

    # Approval
    submitted_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='submitted_expenses',
    )
    submitted_at = models.DateTimeField(_('submitted at'), null=True, blank=True)
    approved_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='approved_expenses',
    )
    approved_at = models.DateTimeField(_('approved at'), null=True, blank=True)
    rejected_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='rejected_expenses',
    )
    rejected_at = models.DateTimeField(_('rejected at'), null=True, blank=True)
    rejection_reason = models.TextField(_('rejection reason'), blank=True)

    # Payment
    paid_at = models.DateTimeField(_('paid at'), null=True, blank=True)
    payment_reference = models.CharField(_('payment reference'), max_length=100, blank=True)

    # Recurring
    is_recurring = models.BooleanField(_('recurring'), default=False)
    recurrence_rule = models.CharField(_('recurrence rule'), max_length=100, blank=True)
    parent_expense = models.ForeignKey(
        'self',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='recurring_expenses',
    )

    history = HistoricalRecords()

    class Meta:
        verbose_name = _('expense')
        verbose_name_plural = _('expenses')
        ordering = ['-expense_date', '-created']
        indexes = [
            models.Index(fields=['project', 'status']),
            models.Index(fields=['project', 'expense_date']),
            models.Index(fields=['category', 'expense_date']),
            models.Index(fields=['status']),
        ]

    def __str__(self):
        return f'{self.project.key} - {self.title} ({self.amount} {self.currency})'

    def save(self, *args, **kwargs):
        # Calculate base amount
        self.amount_base = self.amount * self.exchange_rate
        super().save(*args, **kwargs)


class Invoice(TimeStampedUUIDModel, SoftDeleteModel, OwnedModel, ProjectMixin, StatusModel):
    """Invoice for billing."""

    class Status(models.TextChoices):
        DRAFT = 'draft', _('Draft')
        SENT = 'sent', _('Sent')
        VIEWED = 'viewed', _('Viewed')
        PAID = 'paid', _('Paid')
        OVERDUE = 'overdue', _('Overdue')
        CANCELLED = 'cancelled', _('Cancelled')
        REFUNDED = 'refunded', _('Refunded')

    class Type(models.TextChoices):
        STANDARD = 'standard', _('Standard')
        RECURRING = 'recurring', _('Recurring')
        CREDIT_NOTE = 'credit_note', _('Credit Note')

    # Invoice details
    invoice_number = models.CharField(_('invoice number'), max_length=50, unique=True)
    title = models.CharField(_('title'), max_length=255)
    description = models.TextField(_('description'), blank=True)
    invoice_type = models.CharField(_('type'), max_length=20, choices=Type.choices, default=Type.STANDARD)

    # Client
    client_name = models.CharField(_('client name'), max_length=255)
    client_email = models.EmailField(_('client email'))
    client_address = models.TextField(_('client address'), blank=True)

    # Dates
    issue_date = models.DateField(_('issue date'))
    due_date = models.DateField(_('due date'))
    paid_date = models.DateField(_('paid date'), null=True, blank=True)

    # Amounts
    subtotal = models.DecimalField(_('subtotal'), max_digits=15, decimal_places=2, default=0)
    tax_rate = models.DecimalField(_('tax rate'), max_digits=5, decimal_places=2, default=0)
    tax_amount = models.DecimalField(_('tax amount'), max_digits=15, decimal_places=2, default=0)
    discount = models.DecimalField(_('discount'), max_digits=15, decimal_places=2, default=0)
    total = models.DecimalField(_('total'), max_digits=15, decimal_places=2, default=0)
    currency = models.CharField(_('currency'), max_length=3, default='USD')

    # Status
    status = models.CharField(
        _('status'),
        max_length=20,
        choices=Status.choices,
        default=Status.DRAFT,
        db_index=True,
    )

    # Related
    budget = models.ForeignKey(
        Budget,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='invoices',
    )

    # Payment
    payment_method = models.CharField(_('payment method'), max_length=50, blank=True)
    payment_reference = models.CharField(_('payment reference'), max_length=100, blank=True)

    # File
    pdf_file = models.FileField(_('PDF file'), upload_to='invoices/%Y/%m/', blank=True, null=True)

    history = HistoricalRecords()

    class Meta:
        verbose_name = _('invoice')
        verbose_name_plural = _('invoices')
        ordering = ['-issue_date', '-created']
        indexes = [
            models.Index(fields=['project', 'status']),
            models.Index(fields=['client_email', 'status']),
            models.Index(fields=['due_date', 'status']),
        ]

    def __str__(self):
        return f'{self.invoice_number} - {self.client_name} ({self.total} {self.currency})'

    def save(self, *args, **kwargs):
        self.total = self.subtotal + self.tax_amount - self.discount
        if self.status == self.Status.PAID and not self.paid_date:
            self.paid_date = timezone.now().date()
        super().save(*args, **kwargs)

    @property
    def is_overdue(self):
        return self.status in [self.Status.SENT, self.Status.VIEWED] and self.due_date < timezone.now().date()

    @property
    def days_overdue(self):
        if self.is_overdue:
            return (timezone.now().date() - self.due_date).days
        return 0


class InvoiceLine(TimeStampedUUIDModel, OwnedModel):
    """Invoice line item."""

    invoice = models.ForeignKey(
        Invoice,
        on_delete=models.CASCADE,
        related_name='lines',
    )

    # Line details
    description = models.TextField(_('description'))
    quantity = models.DecimalField(_('quantity'), max_digits=10, decimal_places=2, default=1)
    unit_price = models.DecimalField(_('unit price'), max_digits=15, decimal_places=2)
    discount = models.DecimalField(_('discount'), max_digits=15, decimal_places=2, default=0)
    tax_rate = models.DecimalField(_('tax rate'), max_digits=5, decimal_places=2, default=0)

    # Related
    task = models.ForeignKey(
        Task,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='invoice_lines',
    )
    expense = models.ForeignKey(
        Expense,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='invoice_lines',
    )

    history = HistoricalRecords()

    class Meta:
        verbose_name = _('invoice line')
        verbose_name_plural = _('invoice lines')
        ordering = ['invoice', 'created']

    def __str__(self):
        return f'{self.invoice.invoice_number} - {self.description[:50]}'

    @property
    def line_total(self):
        return (self.quantity * self.unit_price) - self.discount

    @property
    def tax_amount(self):
        return self.line_total * (self.tax_rate / 100)

    @property
    def total(self):
        return self.line_total + self.tax_amount


class Forecast(TimeStampedUUIDModel, ProjectMixin):
    """Financial forecast."""

    class Type(models.TextChoices):
        REVENUE = 'revenue', _('Revenue Forecast')
        EXPENSE = 'expense', _('Expense Forecast')
        CASH_FLOW = 'cash_flow', _('Cash Flow Forecast')

    name = models.CharField(_('name'), max_length=255)
    forecast_type = models.CharField(_('type'), max_length=20, choices=Type.choices)
    description = models.TextField(_('description'), blank=True)

    # Period
    period_start = models.DateField(_('period start'))
    period_end = models.DateField(_('period end'))

    # Amounts
    forecasted_amount = models.DecimalField(_('forecasted amount'), max_digits=15, decimal_places=2)
    actual_amount = models.DecimalField(_('actual amount'), max_digits=15, decimal_places=2, default=0)

    # Confidence
    confidence = models.PositiveIntegerField(_('confidence %'), default=80, help_text='Confidence level 0-100')

    # Basis
    based_on_budget = models.ForeignKey(
        Budget,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='forecasts',
    )
    assumptions = models.TextField(_('assumptions'), blank=True)

    history = HistoricalRecords()

    class Meta:
        verbose_name = _('forecast')
        verbose_name_plural = _('forecasts')
        ordering = ['project', 'period_start']

    def __str__(self):
        return f'{self.project.key} - {self.name}'

    @property
    def variance(self):
        return self.actual_amount - self.forecasted_amount

    @property
    def accuracy(self):
        if self.forecasted_amount == 0:
            return 0
        return round((1 - abs(self.variance) / self.forecasted_amount) * 100, 2)