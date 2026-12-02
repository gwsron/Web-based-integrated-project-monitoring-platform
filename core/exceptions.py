"""
Custom exceptions for Project Monitoring Platform.
"""
from rest_framework.views import exception_handler
from rest_framework.response import Response
from rest_framework import status
from django.core.exceptions import ValidationError, PermissionDenied
from django.http import Http404
import logging

logger = logging.getLogger(__name__)


class ProjectMonitorException(Exception):
    """Base exception for Project Monitor."""
    default_message = 'An error occurred'
    default_code = 'error'
    status_code = status.HTTP_400_BAD_REQUEST

    def __init__(self, message=None, code=None, details=None):
        self.message = message or self.default_message
        self.code = code or self.default_code
        self.details = details or {}
        super().__init__(self.message)


class NotFoundError(ProjectMonitorException):
    """Resource not found."""
    default_message = 'Resource not found'
    default_code = 'not_found'
    status_code = status.HTTP_404_NOT_FOUND


class PermissionError(ProjectMonitorException):
    """Permission denied."""
    default_message = 'Permission denied'
    default_code = 'permission_denied'
    status_code = status.HTTP_403_FORBIDDEN


class ValidationError(ProjectMonitorException):
    """Validation error."""
    default_message = 'Validation failed'
    default_code = 'validation_error'
    status_code = status.HTTP_400_BAD_REQUEST


class ConflictError(ProjectMonitorException):
    """Resource conflict."""
    default_message = 'Resource conflict'
    default_code = 'conflict'
    status_code = status.HTTP_409_CONFLICT


class RateLimitError(ProjectMonitorException):
    """Rate limit exceeded."""
    default_message = 'Rate limit exceeded'
    default_code = 'rate_limit_exceeded'
    status_code = status.HTTP_429_TOO_MANY_REQUESTS


class IntegrationError(ProjectMonitorException):
    """Third-party integration error."""
    default_message = 'Integration error'
    default_code = 'integration_error'
    status_code = status.HTTP_502_BAD_GATEWAY


class WebhookError(ProjectMonitorException):
    """Webhook delivery error."""
    default_message = 'Webhook delivery failed'
    default_code = 'webhook_error'
    status_code = status.HTTP_500_INTERNAL_SERVER_ERROR


def custom_exception_handler(exc, context):
    """Custom DRF exception handler."""
    # Call DRF's default handler first
    response = exception_handler(exc, context)

    # Handle our custom exceptions
    if isinstance(exc, ProjectMonitorException):
        return Response(
            {
                'error': {
                    'code': exc.code,
                    'message': exc.message,
                    'details': exc.details,
                }
            },
            status=exc.status_code,
        )

    # Handle Django ValidationError
    if isinstance(exc, ValidationError):
        return Response(
            {
                'error': {
                    'code': 'validation_error',
                    'message': 'Validation failed',
                    'details': exc.message_dict if hasattr(exc, 'message_dict') else exc.messages,
                }
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    # Handle PermissionDenied
    if isinstance(exc, PermissionDenied):
        return Response(
            {
                'error': {
                    'code': 'permission_denied',
                    'message': str(exc) or 'Permission denied',
                    'details': {},
                }
            },
            status=status.HTTP_403_FORBIDDEN,
        )

    # Handle Http404
    if isinstance(exc, Http404):
        return Response(
            {
                'error': {
                    'code': 'not_found',
                    'message': 'Resource not found',
                    'details': {},
                }
            },
            status=status.HTTP_404_NOT_FOUND,
        )

    # Log unhandled exceptions
    if response is None:
        logger.exception('Unhandled exception', exc_info=exc)
        return Response(
            {
                'error': {
                    'code': 'internal_error',
                    'message': 'An internal server error occurred',
                    'details': {},
                }
            },
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

    # Format DRF's default response
    if response is not None:
        custom_data = {
            'error': {
                'code': 'error',
                'message': 'An error occurred',
                'details': response.data,
            }
        }
        response.data = custom_data

    return response