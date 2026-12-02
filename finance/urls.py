"""
URLs for Finance app.
"""
from django.urls import path, include
from rest_framework.routers import DefaultRouter
from rest_framework_nested import routers

from finance.views import (
    CostCenterViewSet, BudgetViewSet, ExpenseCategoryViewSet,
    ExpenseViewSet, InvoiceViewSet, InvoiceLineViewSet,
    ForecastViewSet, FinanceReportViewSet,
)

# Main router
router = DefaultRouter()
router.register(r'cost-centers', CostCenterViewSet, basename='cost-center')
router.register(r'budgets', BudgetViewSet, basename='budget')
router.register(r'expense-categories', ExpenseCategoryViewSet, basename='expense-category')
router.register(r'expenses', ExpenseViewSet, basename='expense')
router.register(r'invoices', InvoiceViewSet, basename='invoice')
router.register(r'invoice-lines', InvoiceLineViewSet, basename='invoice-line')
router.register(r'forecasts', ForecastViewSet, basename='forecast')
router.register(r'reports', FinanceReportViewSet, basename='finance-report')

urlpatterns = [
    path('', include(router.urls)),
]