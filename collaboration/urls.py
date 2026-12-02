"""
URLs for Collaboration app.
"""
from django.urls import path, include
from rest_framework.routers import DefaultRouter

from collaboration.views import (
    CommentViewSet, MentionViewSet, NotificationViewSet,
    NotificationPreferenceViewSet, ReactionViewSet,
    ActivityViewSet, WatchViewSet, AnnouncementViewSet,
)

# Main router
router = DefaultRouter()
router.register(r'comments', CommentViewSet, basename='comment')
router.register(r'mentions', MentionViewSet, basename='mention')
router.register(r'notifications', NotificationViewSet, basename='notification')
router.register(r'notification-preferences', NotificationPreferenceViewSet, basename='notification-preference')
router.register(r'reactions', ReactionViewSet, basename='reaction')
router.register(r'activity', ActivityViewSet, basename='activity')
router.register(r'watches', WatchViewSet, basename='watch')
router.register(r'announcements', AnnouncementViewSet, basename='announcement')

urlpatterns = [
    path('', include(router.urls)),
]