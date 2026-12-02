"""
URL configuration for Dashboard app.
"""
from django.urls import path
from dashboard import views

app_name = 'dashboard'

urlpatterns = [
    # Main dashboard
    path('', views.DashboardHomeView.as_view(), name='home'),
    
    # Dashboard CRUD
    path('dashboards/', views.DashboardListView.as_view(), name='list'),
    path('dashboards/create/', views.DashboardCreateView.as_view(), name='create'),
    path('dashboards/<int:pk>/', views.DashboardDetailView.as_view(), name='detail'),
    path('dashboards/<int:pk>/edit/', views.DashboardUpdateView.as_view(), name='update'),
    path('dashboards/<int:pk>/delete/', views.DashboardDeleteView.as_view(), name='delete'),
    
    # 3D Dashboard
    path('dashboards/<int:pk>/3d/', views.Dashboard3DView.as_view(), name='detail_3d'),
    
    # Widgets
    path('dashboards/<int:dashboard_pk>/widgets/create/', views.WidgetCreateView.as_view(), name='widget_create'),
    path('widgets/<int:pk>/edit/', views.WidgetUpdateView.as_view(), name='widget_update'),
    path('widgets/<int:pk>/delete/', views.WidgetDeleteView.as_view(), name='widget_delete'),
    
    # 3D Scenes
    path('3d/scenes/', views.ThreeDSceneListView.as_view(), name='3d_scene_list'),
    path('3d/scenes/create/', views.ThreeDSceneCreateView.as_view(), name='3d_scene_create'),
    path('3d/scenes/<int:pk>/', views.ThreeDSceneDetailView.as_view(), name='3d_scene_detail'),
    path('3d/scenes/<int:pk>/edit/', views.ThreeDSceneUpdateView.as_view(), name='3d_scene_update'),
    
    # API
    path('dashboards/<int:pk>/api/', views.dashboard_data_api, name='data_api'),
    path('projects/<int:project_id>/3d/api/', views.project_3d_data_api, name='project_3d_api'),
    
    # HTMX Partials
    path('widgets/<int:widget_id>/partial/', views.dashboard_widget_partial, name='widget_partial'),
    path('projects/<int:project_id>/stats/', views.project_stats_partial, name='project_stats_partial'),
    path('projects/<int:project_id>/tasks/partial/', views.task_list_partial, name='task_list_partial'),
]