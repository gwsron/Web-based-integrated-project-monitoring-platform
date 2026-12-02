"""
URLs for Core app.
"""
from django.urls import path
from core.views import HomeView, DashboardView, HealthCheckView, SearchView, SetOrganizationView, SetProjectView

urlpatterns = [
    path('', HomeView.as_view(), name='home'),
    path('dashboard/', DashboardView.as_view(), name='dashboard'),
    path('health/', HealthCheckView.as_view(), name='health_check'),
    path('search/', SearchView.as_view(), name='global_search'),
    path('switch-organization/', SetOrganizationView.as_view(), name='switch_organization'),
    path('switch-project/', SetProjectView.as_view(), name='switch_project'),
]