from django.urls import URLPattern, path, include
from rest_framework.routers import DefaultRouter
from .views import CostPlanViewset

router = DefaultRouter()
router.register(r'cost_plan', CostPlanViewset, basename='costplan')

urlpatterns = [
    path('', include(router.urls)),
]
