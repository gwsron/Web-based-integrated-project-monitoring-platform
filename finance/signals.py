"""
Signals for Finance app.
"""
from django.db.models.signals import post_save, post_delete
from django.dispatch import receiver
from django.utils import timezone

from finance.models import Budget, BudgetLine, Expense, Invoice, InvoiceLine
from accounts.models import AuditLog
from core.signals import budget_created, expense_submitted, expense_approved, invoice_generated


@receiver(post_save, sender=Budget)
def budget_post_save(sender, instance, created, **kwargs):
    """Handle budget creation/update."""
    if created:
        budget_created.send(sender=sender, budget=instance)

    AuditLog.objects.create(
        user=instance.updated_by,
        organization=instance.project.organization,
        project=instance.project,
        action=AuditLog.Action.CREATE if created else AuditLog.Action.UPDATE,
        resource_type='Budget',
        resource_id=instance.id,
        resource_repr=f'{instance.project.key} - {instance.name}',
    )


@receiver(post_save, sender=BudgetLine)
def budget_line_post_save(sender, instance, created, **kwargs):
    """Handle budget line creation/update."""
    # Update parent budget totals
    budget = instance.budget
    budget.planned_amount = budget.lines.aggregate(total=models.Sum('planned_amount'))['total'] or 0
    budget.actual_amount = budget.lines.aggregate(total=models.Sum('actual_amount'))['total'] or 0
    budget.save(update_fields=['planned_amount', 'actual_amount'])


@receiver(post_delete, sender=BudgetLine)
def budget_line_post_delete(sender, instance, **kwargs):
    """Handle budget line deletion."""
    budget = instance.budget
    budget.planned_amount = budget.lines.aggregate(total=models.Sum('planned_amount'))['total'] or 0
    budget.actual_amount = budget.lines.aggregate(total=models.Sum('actual_amount'))['total'] or 0
    budget.save(update_fields=['planned_amount', 'actual_amount'])


@receiver(post_save, sender=Expense)
def expense_post_save(sender, instance, created, **kwargs):
    """Handle expense creation/update."""
    if created:
        expense_submitted.send(sender=sender, expense=instance)

    if instance.status == Expense.Status.APPROVED:
        expense_approved.send(sender=sender, expense=instance)

        # Update budget line
        if instance.budget_line:
            instance.budget_line.actual_amount = instance.budget_line.expenses.filter(
                status=Expense.Status.APPROVED
            ).aggregate(total=models.Sum('amount_base'))['total'] or 0
            instance.budget_line.save(update_fields=['actual_amount'])

            # Update budget
            budget = instance.budget_line.budget
            budget.actual_amount = budget.lines.aggregate(total=models.Sum('actual_amount'))['total'] or 0

            # Check if budget exceeded
            if budget.actual_amount > budget.approved_amount and budget.status == Budget.Status.ACTIVE:
                budget.status = Budget.Status.EXCEEDED

            budget.save(update_fields=['actual_amount', 'status'])

    AuditLog.objects.create(
        user=instance.updated_by,
        organization=instance.project.organization,
        project=instance.project,
        action=AuditLog.Action.CREATE if created else AuditLog.Action.UPDATE,
        resource_type='Expense',
        resource_id=instance.id,
        resource_repr=f'{instance.project.key} - {instance.title} ({instance.amount} {instance.currency})',
    )


@receiver(post_save, sender=Invoice)
def invoice_post_save(sender, instance, created, **kwargs):
    """Handle invoice creation/update."""
    if created:
        invoice_generated.send(sender=sender, invoice=instance)

    AuditLog.objects.create(
        user=instance.updated_by,
        organization=instance.project.organization,
        project=instance.project,
        action=AuditLog.Action.CREATE if created else AuditLog.Action.UPDATE,
        resource_type='Invoice',
        resource_id=instance.id,
        resource_repr=f'{instance.invoice_number} - {instance.client_name} ({instance.total} {instance.currency})',
    )


@receiver(post_save, sender=InvoiceLine)
def invoice_line_post_save(sender, instance, created, **kwargs):
    """Handle invoice line creation/update."""
    # Recalculate invoice totals
    invoice = instance.invoice
    invoice.subtotal = sum(l.line_total for l in invoice.lines.all())
    invoice.tax_amount = sum(l.tax_amount for l in invoice.lines.all())
    invoice.total = invoice.subtotal + invoice.tax_amount - invoice.discount
    invoice.save(update_fields=['subtotal', 'tax_amount', 'total'])


@receiver(post_delete, sender=InvoiceLine)
def invoice_line_post_delete(sender, instance, **kwargs):
    """Handle invoice line deletion."""
    invoice = instance.invoice
    invoice.subtotal = sum(l.line_total for l in invoice.lines.all())
    invoice.tax_amount = sum(l.tax_amount for l in invoice.lines.all())
    invoice.total = invoice.subtotal + invoice.tax_amount - invoice.discount
    invoice.save(update_fields=['subtotal', 'tax_amount', 'total'])


# Import models at bottom
from django.db import models