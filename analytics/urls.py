"""
URL configuration for Analytics app.
"""
from django.urls import path
from analytics import views

app_name = 'analytics'

urlpatterns = [
    # Analytics Dashboard
    path('', views.AnalyticsDashboardView.as_view(), name='dashboard'),
    
    # Reports
    path('reports/', views.ReportListView.as_view(), name='report_list'),
    path('reports/create/', views.ReportCreateView.as_view(), name='report_create'),
    path('reports/<int:pk>/', views.ReportDetailView.as_view(), name='report_detail'),
    path('reports/<int:pk>/edit/', views.ReportUpdateView.as_view(), name='report_update'),
    path('reports/<int:pk>/delete/', views.ReportDeleteView.as_view(), name='report_delete'),
    
    # Metrics
    path('metrics/', views.MetricListView.as_view(), name='metric_list'),
    path('metrics/create/', views.MetricCreateView.as_view(), name='metric_create'),
    
    # API
    path('reports/<int:pk>/api/', views.report_data_api, name='report_data_api'),
    path('projects/<int:pk>/api/', views.project_analytics_api, name='project_analytics_api'),
    
    # HTMX Partials
    path('reports/<int:pk>/chart/<str:chart_name>/', views.report_chart_partial, name='report_chart_partial'),
    path('projects/<int:pk>/health/', views.project_health_card_partial, name='project_health_partial'),
]