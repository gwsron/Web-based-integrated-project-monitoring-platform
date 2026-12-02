"""
URLs for Risks app.
"""
from django.urls import path, include
from rest_framework.routers import DefaultRouter
from rest_framework_nested import routers

from risks.views import (
    RiskCategoryViewSet, RiskViewSet, RiskMitigationViewSet,
    IssueViewSet, RAIDLogViewSet, RiskAssessmentViewSet, RiskRegisterViewSet,
)

# Main router
router = DefaultRouter()
router.register(r'risk-categories', RiskCategoryViewSet, basename='risk-category')
router.register(r'risks', RiskViewSet, basename='risk')
router.register(r'risk-mitigations', RiskMitigationViewSet, basename='risk-mitigation')
router.register(r'issues', IssueViewSet, basename='issue')
router.register(r'raid-log', RAIDLogViewSet, basename='raid-log')
router.register(r'risk-assessments', RiskAssessmentViewSet, basename='risk-assessment')
router.register(r'risk-registers', RiskRegisterViewSet, basename='risk-register')

# Nested routes
risk_router = routers.NestedSimpleRouter(router, r'risks', lookup='risk')
risk_router.register(r'mitigations', RiskMitigationViewSet, basename='risk-mitigations')

urlpatterns = [
    path('', include(router.urls)),
    path('', include(risk_router.urls)),
]