# custom_widget
from rest_framework import routers
from custom_widget.views import WidgetViewSet

# router = routers.DefaultRouter()
custom_widget_router = routers.DefaultRouter()
custom_widget_router.register(r'widget', WidgetViewSet, base_name='widget')
