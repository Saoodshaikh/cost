from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import OperationalDelayViewSet

router = DefaultRouter()
router.register(r'operational-delay', OperationalDelayViewSet, basename='operational-delay')

urlpatterns = [
    path('', include(router.urls)),
]
