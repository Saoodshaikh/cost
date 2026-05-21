from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import OperationDelayViewSet

router = DefaultRouter()
router.register(r'operation_delay', OperationDelayViewSet, basename='operation-delay')

urlpatterns = [
    path('', include(router.urls)),
]
