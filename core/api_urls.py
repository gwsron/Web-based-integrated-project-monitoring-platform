"""
API URL configuration for Project Monitor platform.
"""
from django.urls import path, include
from rest_framework.routers import DefaultRouter
from projects.api import ProjectViewSet, MilestoneViewSet
from tasks.api import TaskViewSet, TaskCommentViewSet, KanbanBoardViewSet
from teams.api import UserViewSet, TeamViewSet, MembershipViewSet
from analytics.api import ReportViewSet, MetricViewSet
from dashboard.api import DashboardViewSet, WidgetViewSet

router = DefaultRouter()
router.register(r'projects', ProjectViewSet, basename='project')
router.register(r'milestones', MilestoneViewSet, basename='milestone')
router.register(r'tasks', TaskViewSet, basename='task')
router.register(r'task-comments', TaskCommentViewSet, basename='taskcomment')
router.register(r'boards', KanbanBoardViewSet, basename='board')
router.register(r'users', UserViewSet, basename='user')
router.register(r'teams', TeamViewSet, basename='team')
router.register(r'memberships', MembershipViewSet, basename='membership')
router.register(r'reports', ReportViewSet, basename='report')
router.register(r'metrics', MetricViewSet, basename='metric')
router.register(r'dashboards', DashboardViewSet, basename='dashboard')
router.register(r'widgets', WidgetViewSet, basename='widget')

urlpatterns = [
    path('', include(router.urls)),
    path('auth/', include('rest_framework.urls')),
]