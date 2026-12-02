"""
URLs for Webhooks app.
"""
from django.urls import path, include
from rest_framework.routers import DefaultRouter

from webhooks.views import WebhookReceiverView

urlpatterns = [
    # Public webhook endpoints
    path('<str:provider>/', WebhookReceiverView.as_view(), name='webhook-receiver'),
]