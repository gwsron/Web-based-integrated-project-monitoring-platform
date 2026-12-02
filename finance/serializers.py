"""
Serializers for Finance app.
"""
from rest_framework import serializers
from django.db.models import Sum
from django.utils import timezone

from finance.models import (
    CostCenter, Budget, BudgetLine, ExpenseCategory, Expense,
    Invoice, InvoiceLine, Forecast
)
from accounts.serializers import UserSimpleSerializer
from projects.serializers import ProjectSimpleSerializer, TaskSimpleSerializer


class CostCenterSerializer(serializers.ModelSerializer):
    """Cost center serializer."""
    manager = UserSimpleSerializer(read_only=True)
    children = serializers.SerializerMethodField()
    budget_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = CostCenter
        fields = '__all__'
        read_only_fields = ['id', 'organization', 'created', 'modified']

    def get_children(self, obj):
        children = obj.children.filter(is_active=True)
        return CostCenterSerializer(children, many=True, context=self.context).data


class BudgetLineSerializer(serializers.ModelSerializer):
    """Budget line serializer."""
    cost_center = serializers.SerializerMethodField()
    cost_center_id = serializers.UUIDField(write_only=True, required=False, allow_null=True)
    variance = serializers.DecimalField(max_digits=15, decimal_places=2, read_only=True)

    class Meta:
        model = BudgetLine
        fields = '__all__'
        read_only_fields = ['id', 'budget', 'actual_amount', 'created', 'modified']

    def get_cost_center(self, obj):
        if obj.cost_center:
            return {'id': str(obj.cost_center.id), 'name': obj.cost_center.name, 'code': obj.cost_center.code}
        return None


class BudgetSerializer(serializers.ModelSerializer):
    """Budget serializer."""
    project = ProjectSimpleSerializer(read_only=True)
    cost_center = serializers.SerializerMethodField()
    cost_center_id = serializers.UUIDField(write_only=True, required=False, allow_null=True)
    approved_by = UserSimpleSerializer(read_only=True)
    lines = BudgetLineSerializer(many=True, read_only=True)
    variance = serializers.DecimalField(max_digits=15, decimal_places=2, read_only=True)
    variance_percentage = serializers.DecimalField(max_digits=5, decimal_places=2, read_only=True)
    burn_rate = serializers.DecimalField(max_digits=5, decimal_places=2, read_only=True)
    remaining = serializers.DecimalField(max_digits=15, decimal_places=2, read_only=True)

    class Meta:
        model = Budget
        fields = '__all__'
        read_only_fields = ['id', 'project', 'committed_amount', 'actual_amount', 'approved_by', 'approved_at', 'created', 'modified']


class BudgetCreateSerializer(serializers.ModelSerializer):
    """Serializer for creating budget."""
    lines = BudgetLineSerializer(many=True, required=False)

    class Meta:
        model = Budget
        fields = ['name', 'budget_type', 'description', 'planned_amount', 'approved_amount', 'fiscal_year', 'period_start', 'period_end', 'cost_center_id', 'lines']

    def create(self, validated_data):
        lines_data = validated_data.pop('lines', [])
        request = self.context['request']
        project = self.context['project']

        validated_data['project'] = project

        budget = Budget.objects.create(**validated_data)

        for line_data in lines_data:
            BudgetLine.objects.create(budget=budget, **line_data)

        return budget


class BudgetUpdateSerializer(serializers.ModelSerializer):
    """Serializer for updating budget."""
    lines = BudgetLineSerializer(many=True, required=False)

    class Meta:
        model = Budget
        fields = ['name', 'description', 'planned_amount', 'approved_amount', 'period_start', 'period_end', 'cost_center_id', 'status', 'lines']

    def update(self, instance, validated_data):
        lines_data = validated_data.pop('lines', None)

        instance = super().update(instance, validated_data)

        if lines_data is not None:
            # Update or create lines
            existing_lines = {line.id: line for line in instance.lines.all()}

            for line_data in lines_data:
                line_id = line_data.get('id')
                if line_id and line_id in existing_lines:
                    line = existing_lines.pop(line_id)
                    for key, value in line_data.items():
                        setattr(line, key, value)
                    line.save()
                else:
                    BudgetLine.objects.create(budget=instance, **line_data)

            # Delete removed lines
            for line in existing_lines.values():
                line.delete()

        return instance


class ExpenseCategorySerializer(serializers.ModelSerializer):
    """Expense category serializer."""
    children = serializers.SerializerMethodField()
    expense_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = ExpenseCategory
        fields = '__all__'
        read_only_fields = ['id', 'organization', 'created', 'modified']

    def get_children(self, obj):
        children = obj.children.filter(is_active=True)
        return ExpenseCategorySerializer(children, many=True, context=self.context).data


class ExpenseSerializer(serializers.ModelSerializer):
    """Expense serializer."""
    project = ProjectSimpleSerializer(read_only=True)
    category = ExpenseCategorySerializer(read_only=True)
    category_id = serializers.UUIDField(write_only=True)
    task = TaskSimpleSerializer(read_only=True)
    task_id = serializers.UUIDField(write_only=True, required=False, allow_null=True)
    budget_line = BudgetLineSerializer(read_only=True)
    budget_line_id = serializers.UUIDField(write_only=True, required=False, allow_null=True)
    cost_center = serializers.SerializerMethodField()
    cost_center_id = serializers.UUIDField(write_only=True, required=False, allow_null=True)
    submitted_by = UserSimpleSerializer(read_only=True)
    approved_by = UserSimpleSerializer(read_only=True)
    rejected_by = UserSimpleSerializer(read_only=True)
    receipt_url = serializers.SerializerMethodField()

    class Meta:
        model = Expense
        fields = '__all__'
        read_only_fields = ['id', 'project', 'amount_base', 'submitted_by', 'submitted_at', 'approved_by', 'approved_at', 'rejected_by', 'rejected_at', 'rejection_reason', 'paid_at', 'payment_reference', 'created', 'modified']

    def get_cost_center(self, obj):
        if obj.cost_center:
            return {'id': str(obj.cost_center.id), 'name': obj.cost_center.name, 'code': obj.cost_center.code}
        return None

    def get_receipt_url(self, obj):
        if obj.receipt:
            request = self.context.get('request')
            if request:
                return request.build_absolute_uri(obj.receipt.url)
        return None


class ExpenseCreateSerializer(serializers.ModelSerializer):
    """Serializer for creating expense."""
    class Meta:
        model = Expense
        fields = ['title', 'description', 'expense_type', 'category_id', 'amount', 'currency', 'exchange_rate', 'expense_date', 'task_id', 'budget_line_id', 'cost_center_id', 'vendor', 'invoice_number', 'receipt', 'receipt_required', 'is_recurring', 'recurrence_rule']

    def create(self, validated_data):
        request = self.context['request']
        project = self.context['project']

        validated_data['project'] = project
        validated_data['submitted_by'] = request.user
        validated_data['submitted_at'] = timezone.now()
        validated_data['status'] = Expense.Status.SUBMITTED

        return super().create(validated_data)


class ExpenseApprovalSerializer(serializers.Serializer):
    """Serializer for expense approval."""
    action = serializers.ChoiceField(choices=['approve', 'reject'])
    rejection_reason = serializers.CharField(required=False, allow_blank=True)


class InvoiceLineSerializer(serializers.ModelSerializer):
    """Invoice line serializer."""
    task = TaskSimpleSerializer(read_only=True)
    task_id = serializers.UUIDField(write_only=True, required=False, allow_null=True)
    expense = serializers.SerializerMethodField()
    expense_id = serializers.UUIDField(write_only=True, required=False, allow_null=True)
    line_total = serializers.DecimalField(max_digits=15, decimal_places=2, read_only=True)
    tax_amount = serializers.DecimalField(max_digits=15, decimal_places=2, read_only=True)
    total = serializers.DecimalField(max_digits=15, decimal_places=2, read_only=True)

    class Meta:
        model = InvoiceLine
        fields = '__all__'
        read_only_fields = ['id', 'invoice', 'created', 'modified']

    def get_expense(self, obj):
        if obj.expense:
            return {'id': str(obj.expense.id), 'title': obj.expense.title, 'amount': str(obj.expense.amount)}
        return None


class InvoiceSerializer(serializers.ModelSerializer):
    """Invoice serializer."""
    project = ProjectSimpleSerializer(read_only=True)
    budget = serializers.SerializerMethodField()
    budget_id = serializers.UUIDField(write_only=True, required=False, allow_null=True)
    lines = InvoiceLineSerializer(many=True, read_only=True)
    pdf_url = serializers.SerializerMethodField()
    is_overdue = serializers.BooleanField(read_only=True)
    days_overdue = serializers.IntegerField(read_only=True)

    class Meta:
        model = Invoice
        fields = '__all__'
        read_only_fields = ['id', 'project', 'subtotal', 'tax_amount', 'total', 'pdf_file', 'created', 'modified']

    def get_budget(self, obj):
        if obj.budget:
            return {'id': str(obj.budget.id), 'name': obj.budget.name}
        return None

    def get_pdf_url(self, obj):
        if obj.pdf_file:
            request = self.context.get('request')
            if request:
                return request.build_absolute_uri(obj.pdf_file.url)
        return None


class InvoiceCreateSerializer(serializers.ModelSerializer):
    """Serializer for creating invoice."""
    lines = InvoiceLineSerializer(many=True, required=False)

    class Meta:
        model = Invoice
        fields = ['invoice_number', 'title', 'description', 'invoice_type', 'client_name', 'client_email', 'client_address', 'issue_date', 'due_date', 'tax_rate', 'discount', 'currency', 'budget_id', 'lines']

    def create(self, validated_data):
        lines_data = validated_data.pop('lines', [])
        request = self.context['request']
        project = self.context['project']

        validated_data['project'] = project

        invoice = Invoice.objects.create(**validated_data)

        for line_data in lines_data:
            InvoiceLine.objects.create(invoice=invoice, **line_data)

        # Recalculate totals
        invoice.subtotal = sum(l.line_total for l in invoice.lines.all())
        invoice.tax_amount = sum(l.tax_amount for l in invoice.lines.all())
        invoice.total = invoice.subtotal + invoice.tax_amount - invoice.discount
        invoice.save()

        return invoice


class InvoiceStatusSerializer(serializers.Serializer):
    """Serializer for invoice status update."""
    status = serializers.ChoiceField(choices=Invoice.Status.choices)
    payment_method = serializers.CharField(required=False, allow_blank=True)
    payment_reference = serializers.CharField(required=False, allow_blank=True)


class ForecastSerializer(serializers.ModelSerializer):
    """Forecast serializer."""
    project = ProjectSimpleSerializer(read_only=True)
    based_on_budget = serializers.SerializerMethodField()
    based_on_budget_id = serializers.UUIDField(write_only=True, required=False, allow_null=True)
    variance = serializers.DecimalField(max_digits=15, decimal_places=2, read_only=True)
    accuracy = serializers.DecimalField(max_digits=5, decimal_places=2, read_only=True)

    class Meta:
        model = Forecast
        fields = '__all__'
        read_only_fields = ['id', 'project', 'actual_amount', 'created', 'modified']

    def get_based_on_budget(self, obj):
        if obj.based_on_budget:
            return {'id': str(obj.based_on_budget.id), 'name': obj.based_on_budget.name}
        return None


# Report serializers
class BudgetReportSerializer(serializers.Serializer):
    """Budget vs Actual report."""
    project = ProjectSimpleSerializer()
    fiscal_year = serializers.IntegerField()
    budgets = BudgetSerializer(many=True)
    total_planned = serializers.DecimalField(max_digits=15, decimal_places=2)
    total_approved = serializers.DecimalField(max_digits=15, decimal_places=2)
    total_actual = serializers.DecimalField(max_digits=15, decimal_places=2)
    total_variance = serializers.DecimalField(max_digits=15, decimal_places=2)
    burn_rate = serializers.DecimalField(max_digits=5, decimal_places=2)


class ExpenseReportSerializer(serializers.Serializer):
    """Expense report."""
    project = ProjectSimpleSerializer()
    period_start = serializers.DateField()
    period_end = serializers.DateField()
    expenses = ExpenseSerializer(many=True)
    total_amount = serializers.DecimalField(max_digits=15, decimal_places=2)
    by_category = serializers.DictField()
    by_month = serializers.DictField()


class CashFlowSerializer(serializers.Serializer):
    """Cash flow report."""
    project = ProjectSimpleSerializer()
    period_start = serializers.DateField()
    period_end = serializers.DateField()
    inflows = serializers.DecimalField(max_digits=15, decimal_places=2)
    outflows = serializers.DecimalField(max_digits=15, decimal_places=2)
    net_cash_flow = serializers.DecimalField(max_digits=15, decimal_places=2)
    forecast = ForecastSerializer(many=True)