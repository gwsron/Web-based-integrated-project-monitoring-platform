"""
Views for Finance app.
"""
from rest_framework import viewsets, status, filters
from rest_framework.decorators import action
from rest_framework.response import Response
from django_filters.rest_framework import DjangoFilterBackend
from django.db.models import Q, Sum, Count
from django.utils import timezone

from finance.models import (
    CostCenter, Budget, BudgetLine, ExpenseCategory, Expense,
    Invoice, InvoiceLine, Forecast
)
from finance.serializers import (
    CostCenterSerializer,
    BudgetSerializer, BudgetCreateSerializer, BudgetUpdateSerializer,
    ExpenseCategorySerializer,
    ExpenseSerializer, ExpenseCreateSerializer, ExpenseApprovalSerializer,
    InvoiceSerializer, InvoiceCreateSerializer, InvoiceStatusSerializer,
    ForecastSerializer,
    BudgetReportSerializer, ExpenseReportSerializer, CashFlowSerializer,
)
from core.permissions import IsProjectMember, IsProjectManager, CanManageProjectFinance


class CostCenterViewSet(viewsets.ModelViewSet):
    """ViewSet for Cost Center management."""
    queryset = CostCenter.objects.select_related('organization', 'manager').prefetch_related('children')
    serializer_class = CostCenterSerializer
    permission_classes = [IsProjectManager]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    search_fields = ['name', 'code', 'description']
    filterset_fields = ['organization', 'is_active', 'parent']
    ordering = ['organization', 'code']

    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return self.queryset

        org_ids = user.organizations.filter(is_active=True).values_list('id', flat=True)
        return self.queryset.filter(organization_id__in=org_ids)


class BudgetViewSet(viewsets.ModelViewSet):
    """ViewSet for Budget management."""
    queryset = Budget.objects.select_related('project', 'cost_center', 'approved_by').prefetch_related('lines__cost_center')
    serializer_class = BudgetSerializer
    permission_classes = [CanManageProjectFinance]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    search_fields = ['name', 'description']
    filterset_fields = ['project', 'budget_type', 'status', 'fiscal_year']
    ordering_fields = ['fiscal_year', 'period_start', 'created']
    ordering = ['project', '-fiscal_year', 'name']

    def get_serializer_class(self):
        if self.action == 'create':
            return BudgetCreateSerializer
        elif self.action in ['update', 'partial_update']:
            return BudgetUpdateSerializer
        return BudgetSerializer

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
    def approve(self, request, pk=None):
        """Approve budget."""
        budget = self.get_object()
        if budget.status != Budget.Status.PENDING_APPROVAL:
            return Response({'detail': 'Only pending approval budgets can be approved'}, status=status.HTTP_400_BAD_REQUEST)

        budget.status = Budget.Status.APPROVED
        budget.approved_by = request.user
        budget.approved_at = timezone.now()
        budget.save(update_fields=['status', 'approved_by', 'approved_at', 'modified'])

        return Response(BudgetSerializer(budget, context={'request': request}).data)

    @action(detail=True, methods=['post'])
    def activate(self, request, pk=None):
        """Activate approved budget."""
        budget = self.get_object()
        if budget.status != Budget.Status.APPROVED:
            return Response({'detail': 'Only approved budgets can be activated'}, status=status.HTTP_400_BAD_REQUEST)

        budget.status = Budget.Status.ACTIVE
        budget.save(update_fields=['status', 'modified'])

        return Response(BudgetSerializer(budget, context={'request': request}).data)

    @action(detail=True, methods=['get'])
    def report(self, request, pk=None):
        """Get budget vs actual report."""
        budget = self.get_object()

        lines = budget.lines.all()
        total_planned = lines.aggregate(total=Sum('planned_amount'))['total'] or 0
        total_actual = lines.aggregate(total=Sum('actual_amount'))['total'] or 0

        by_category = dict(
            lines.values('category').annotate(
                planned=Sum('planned_amount'),
                actual=Sum('actual_amount')
            ).values_list('category', 'planned', 'actual')
        )

        report_data = {
            'project': budget.project,
            'fiscal_year': budget.fiscal_year,
            'budgets': [budget],
            'total_planned': total_planned,
            'total_approved': budget.approved_amount,
            'total_actual': budget.actual_amount,
            'total_variance': budget.variance,
            'burn_rate': budget.burn_rate,
        }

        serializer = BudgetReportSerializer(report_data)
        return Response(serializer.data)


class ExpenseCategoryViewSet(viewsets.ModelViewSet):
    """ViewSet for Expense Category management."""
    queryset = ExpenseCategory.objects.select_related('organization', 'parent').prefetch_related('children')
    serializer_class = ExpenseCategorySerializer
    permission_classes = [IsProjectManager]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    search_fields = ['name', 'code', 'description']
    filterset_fields = ['organization', 'is_active', 'is_billable', 'parent']
    ordering = ['organization', 'order', 'name']

    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return self.queryset

        org_ids = user.organizations.filter(is_active=True).values_list('id', flat=True)
        return self.queryset.filter(organization_id__in=org_ids)


class ExpenseViewSet(viewsets.ModelViewSet):
    """ViewSet for Expense management."""
    queryset = Expense.objects.select_related(
        'project', 'category', 'task', 'budget_line', 'cost_center',
        'submitted_by', 'approved_by', 'rejected_by'
    )
    serializer_class = ExpenseSerializer
    permission_classes = [IsProjectMember]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    search_fields = ['title', 'description', 'vendor', 'invoice_number']
    filterset_fields = ['project', 'category', 'status', 'expense_type']
    ordering_fields = ['expense_date', 'amount', 'created']
    ordering = ['-expense_date', '-created']

    def get_serializer_class(self):
        if self.action == 'create':
            return ExpenseCreateSerializer
        return ExpenseSerializer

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
        serializer.save(project=project, submitted_by=self.request.user)

    def get_project(self):
        project_id = self.request.data.get('project') or self.request.query_params.get('project')
        if not project_id and hasattr(self.request, 'project'):
            project_id = self.request.project.id
        if project_id:
            from projects.models import Project
            return Project.objects.get(id=project_id)
        return None

    @action(detail=True, methods=['post'])
    def approve(self, request, pk=None):
        """Approve or reject expense."""
        expense = self.get_object()
        if expense.status != Expense.Status.SUBMITTED:
            return Response({'detail': 'Only submitted expenses can be approved/rejected'}, status=status.HTTP_400_BAD_REQUEST)

        serializer = ExpenseApprovalSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        if serializer.validated_data['action'] == 'approve':
            expense.status = Expense.Status.APPROVED
            expense.approved_by = request.user
            expense.approved_at = timezone.now()
        else:
            expense.status = Expense.Status.REJECTED
            expense.rejected_by = request.user
            expense.rejected_at = timezone.now()
            expense.rejection_reason = serializer.validated_data.get('rejection_reason', '')

        expense.save(update_fields=['status', 'approved_by', 'approved_at', 'rejected_by', 'rejected_at', 'rejection_reason', 'modified'])

        # Update budget line actual amount if linked
        if expense.budget_line:
            expense.budget_line.actual_amount = expense.budget_line.expenses.filter(
                status=Expense.Status.APPROVED
            ).aggregate(total=Sum('amount_base'))['total'] or 0
            expense.budget_line.save(update_fields=['actual_amount'])

            # Update budget actual amount
            budget = expense.budget_line.budget
            budget.actual_amount = budget.lines.aggregate(total=Sum('actual_amount'))['total'] or 0
            budget.save(update_fields=['actual_amount'])

            # Check if budget exceeded
            if budget.actual_amount > budget.approved_amount and budget.status == Budget.Status.ACTIVE:
                budget.status = Budget.Status.EXCEEDED
                budget.save(update_fields=['status'])

        return Response(ExpenseSerializer(expense, context={'request': request}).data)

    @action(detail=False, methods=['get'])
    def report(self, request):
        """Get expense report."""
        project_id = request.query_params.get('project_id')
        period_start = request.query_params.get('period_start')
        period_end = request.query_params.get('period_end')

        if not project_id and hasattr(request, 'project'):
            project_id = request.project.id

        if not project_id:
            return Response({'detail': 'project_id required'}, status=status.HTTP_400_BAD_REQUEST)

        if not period_start or not period_end:
            # Default to current month
            today = timezone.now().date()
            period_start = today.replace(day=1)
            if today.month == 12:
                period_end = today.replace(year=today.year + 1, month=1, day=1) - timezone.timedelta(days=1)
            else:
                period_end = today.replace(month=today.month + 1, day=1) - timezone.timedelta(days=1)
        else:
            period_start = timezone.datetime.strptime(period_start, '%Y-%m-%d').date()
            period_end = timezone.datetime.strptime(period_end, '%Y-%m-%d').date()

        from projects.models import Project
        try:
            project = Project.objects.get(id=project_id)
        except Project.DoesNotExist:
            return Response({'detail': 'Project not found'}, status=status.HTTP_404_NOT_FOUND)

        expenses = Expense.objects.filter(
            project=project,
            expense_date__gte=period_start,
            expense_date__lte=period_end,
            status=Expense.Status.APPROVED,
        ).select_related('category')

        total_amount = expenses.aggregate(total=Sum('amount_base'))['total'] or 0

        # By category
        by_category = dict(
            expenses.values('category__name').annotate(total=Sum('amount_base')).values_list('category__name', 'total')
        )

        # By month
        by_month = {}
        for exp in expenses:
            month_key = exp.expense_date.strftime('%Y-%m')
            by_month[month_key] = by_month.get(month_key, 0) + float(exp.amount_base)

        report_data = {
            'project': project,
            'period_start': period_start,
            'period_end': period_end,
            'expenses': expenses,
            'total_amount': total_amount,
            'by_category': by_category,
            'by_month': by_month,
        }

        serializer = ExpenseReportSerializer(report_data)
        return Response(serializer.data)


class InvoiceViewSet(viewsets.ModelViewSet):
    """ViewSet for Invoice management."""
    queryset = Invoice.objects.select_related('project', 'budget').prefetch_related('lines__task')
    serializer_class = InvoiceSerializer
    permission_classes = [CanManageProjectFinance]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    search_fields = ['invoice_number', 'title', 'client_name', 'client_email']
    filterset_fields = ['project', 'status', 'invoice_type']
    ordering_fields = ['issue_date', 'due_date', 'total', 'created']
    ordering = ['-issue_date', '-created']

    def get_serializer_class(self):
        if self.action == 'create':
            return InvoiceCreateSerializer
        return InvoiceSerializer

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
    def update_status(self, request, pk=None):
        """Update invoice status."""
        invoice = self.get_object()
        serializer = InvoiceStatusSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        new_status = serializer.validated_data['status']
        valid_transitions = {
            Invoice.Status.DRAFT: [Invoice.Status.SENT, Invoice.Status.CANCELLED],
            Invoice.Status.SENT: [Invoice.Status.VIEWED, Invoice.Status.PAID, Invoice.Status.CANCELLED, Invoice.Status.OVERDUE],
            Invoice.Status.VIEWED: [Invoice.Status.PAID, Invoice.Status.CANCELLED, Invoice.Status.OVERDUE],
            Invoice.Status.OVERDUE: [Invoice.Status.PAID, Invoice.Status.CANCELLED],
        }

        if new_status not in valid_transitions.get(invoice.status, []):
            return Response({'detail': f'Invalid transition from {invoice.status} to {new_status}'}, status=status.HTTP_400_BAD_REQUEST)

        invoice.status = new_status

        if new_status == Invoice.Status.PAID:
            invoice.paid_date = timezone.now().date()
            invoice.payment_method = serializer.validated_data.get('payment_method', '')
            invoice.payment_reference = serializer.validated_data.get('payment_reference', '')

        invoice.save(update_fields=['status', 'paid_date', 'payment_method', 'payment_reference', 'modified'])

        return Response(InvoiceSerializer(invoice, context={'request': request}).data)

    @action(detail=True, methods=['post'])
    def send(self, request, pk=None):
        """Mark invoice as sent."""
        invoice = self.get_object()
        if invoice.status != Invoice.Status.DRAFT:
            return Response({'detail': 'Only draft invoices can be sent'}, status=status.HTTP_400_BAD_REQUEST)

        invoice.status = Invoice.Status.SENT
        invoice.save(update_fields=['status', 'modified'])

        # TODO: Send invoice email

        return Response(InvoiceSerializer(invoice, context={'request': request}).data)

    @action(detail=False, methods=['get'])
    def overdue(self, request):
        """Get overdue invoices."""
        invoices = self.get_queryset().filter(
            status__in=[Invoice.Status.SENT, Invoice.Status.VIEWED],
            due_date__lt=timezone.now().date()
        )
        serializer = self.get_serializer(invoices, many=True)
        return Response(serializer.data)


class InvoiceLineViewSet(viewsets.ModelViewSet):
    """ViewSet for Invoice Line management."""
    queryset = InvoiceLine.objects.select_related('invoice', 'task', 'expense')
    serializer_class = InvoiceLineSerializer
    permission_classes = [CanManageProjectFinance]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ['invoice']
    ordering = ['invoice', 'created']

    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return self.queryset

        project_ids = user.projects.filter(is_active=True).values_list('id', flat=True)
        return self.queryset.filter(invoice__project_id__in=project_ids)


class ForecastViewSet(viewsets.ModelViewSet):
    """ViewSet for Forecast management."""
    queryset = Forecast.objects.select_related('project', 'based_on_budget')
    serializer_class = ForecastSerializer
    permission_classes = [CanManageProjectFinance]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ['project', 'forecast_type']
    ordering = ['project', 'period_start']

    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return self.queryset

        project_ids = user.projects.filter(is_active=True).values_list('id', flat=True)
        return self.queryset.filter(project_id__in=project_ids)


# Financial reports
class FinanceReportViewSet(viewsets.ViewSet):
    """ViewSet for financial reports."""
    permission_classes = [CanManageProjectFinance]

    @action(detail=False, methods=['get'])
    def budget_report(self, request):
        """Get budget report for project/organization."""
        project_id = request.query_params.get('project_id')
        fiscal_year = request.query_params.get('fiscal_year', timezone.now().year)

        if not project_id and hasattr(request, 'project'):
            project_id = request.project.id

        if not project_id:
            return Response({'detail': 'project_id required'}, status=status.HTTP_400_BAD_REQUEST)

        from projects.models import Project
        try:
            project = Project.objects.get(id=project_id)
        except Project.DoesNotExist:
            return Response({'detail': 'Project not found'}, status=status.HTTP_404_NOT_FOUND)

        budgets = Budget.objects.filter(project=project, fiscal_year=fiscal_year)

        total_planned = budgets.aggregate(total=Sum('planned_amount'))['total'] or 0
        total_approved = budgets.aggregate(total=Sum('approved_amount'))['total'] or 0
        total_actual = budgets.aggregate(total=Sum('actual_amount'))['total'] or 0
        total_variance = total_actual - total_approved
        burn_rate = (total_actual / total_approved * 100) if total_approved > 0 else 0

        report_data = {
            'project': project,
            'fiscal_year': fiscal_year,
            'budgets': budgets,
            'total_planned': total_planned,
            'total_approved': total_approved,
            'total_actual': total_actual,
            'total_variance': total_variance,
            'burn_rate': round(burn_rate, 2),
        }

        serializer = BudgetReportSerializer(report_data)
        return Response(serializer.data)

    @action(detail=False, methods=['get'])
    def cash_flow(self, request):
        """Get cash flow report."""
        project_id = request.query_params.get('project_id')
        period_start = request.query_params.get('period_start')
        period_end = request.query_params.get('period_end')

        if not project_id and hasattr(request, 'project'):
            project_id = request.project.id

        if not project_id:
            return Response({'detail': 'project_id required'}, status=status.HTTP_400_BAD_REQUEST)

        from projects.models import Project
        try:
            project = Project.objects.get(id=project_id)
        except Project.DoesNotExist:
            return Response({'detail': 'Project not found'}, status=status.HTTP_404_NOT_FOUND)

        if not period_start or not period_end:
            today = timezone.now().date()
            period_start = today.replace(day=1)
            if today.month == 12:
                period_end = today.replace(year=today.year + 1, month=1, day=1) - timezone.timedelta(days=1)
            else:
                period_end = today.replace(month=today.month + 1, day=1) - timezone.timedelta(days=1)
        else:
            period_start = timezone.datetime.strptime(period_start, '%Y-%m-%d').date()
            period_end = timezone.datetime.strptime(period_end, '%Y-%m-%d').date()

        # Inflows (income, paid invoices)
        inflows = Invoice.objects.filter(
            project=project,
            status=Invoice.Status.PAID,
            paid_date__gte=period_start,
            paid_date__lte=period_end,
        ).aggregate(total=Sum('total'))['total'] or 0

        # Outflows (approved expenses)
        outflows = Expense.objects.filter(
            project=project,
            status=Expense.Status.APPROVED,
            expense_date__gte=period_start,
            expense_date__lte=period_end,
        ).aggregate(total=Sum('amount_base'))['total'] or 0

        net_cash_flow = inflows - outflows

        # Forecasts
        forecasts = Forecast.objects.filter(
            project=project,
            period_start__gte=period_start,
            period_end__lte=period_end,
        )

        report_data = {
            'project': project,
            'period_start': period_start,
            'period_end': period_end,
            'inflows': inflows,
            'outflows': outflows,
            'net_cash_flow': net_cash_flow,
            'forecast': ForecastSerializer(forecasts, many=True, context={'request': request}).data,
        }

        serializer = CashFlowSerializer(report_data)
        return Response(serializer.data)