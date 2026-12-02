"""
Views for Webhooks app.
"""
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_exempt
import logging

from webhooks.handlers import handle_webhook

logger = logging.getLogger(__name__)


@method_decorator(csrf_exempt, name='dispatch')
class WebhookReceiverView(APIView):
    """
    Generic webhook receiver for all providers.
    """

    authentication_classes = []  # No authentication for webhooks
    permission_classes = []      # No permission checks for webhooks

    def post(self, request, provider):
        """Handle incoming webhook."""
        try:
            result = handle_webhook(provider, request)
            return Response(result, status=status.HTTP_200_OK)
        except ValueError as e:
            logger.warning(f'Webhook error for {provider}: {e}')
            return Response({'status': 'error', 'message': str(e)}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            logger.exception(f'Webhook processing failed for {provider}')
            return Response({'status': 'error', 'message': 'Internal server error'}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    def get(self, request, provider):
        """Handle webhook verification (e.g., Slack URL verification)."""
        # For Slack URL verification
        challenge = request.query_params.get('challenge')
        if challenge:
            return Response({'challenge': challenge})
        return Response({'status': 'ok'})