"""
WebSocket routing for Project Monitoring Platform.
"""
from django.urls import re_path
from channels.routing import ProtocolTypeRouter, URLRouter
from channels.auth import AuthMiddlewareStack

from core.consumers import (
    NotificationConsumer,
    TaskConsumer,
    SprintConsumer,
    BoardConsumer,
    DashboardConsumer,
    PresenceConsumer,
)

websocket_urlpatterns = [
    # Notifications
    re_path(r'ws/notifications/$', NotificationConsumer.as_asgi()),

    # Task updates
    re_path(r'ws/projects/(?P<project_id>[^/]+)/tasks/$', TaskConsumer.as_asgi()),
    re_path(r'ws/tasks/(?P<task_id>[^/]+)/$', TaskConsumer.as_asgi()),

    # Sprint updates
    re_path(r'ws/projects/(?P<project_id>[^/]+)/sprints/$', SprintConsumer.as_asgi()),

    # Board updates (Kanban/Scrum)
    re_path(r'ws/boards/(?P<board_id>[^/]+)/$', BoardConsumer.as_asgi()),

    # Dashboard widgets
    re_path(r'ws/dashboard/(?P<dashboard_id>[^/]+)/$', DashboardConsumer.as_asgi()),

    # User presence
    re_path(r'ws/presence/(?P<room_id>[^/]+)/$', PresenceConsumer.as_asgi()),
]