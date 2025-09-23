from cloud.cloudbilling.views import AzureBillingViewSet
from custom_widget.utils import get_assets_count, get_assets_stat
from rest_framework import serializers
from .models import Widget


class WidgetSerializer(serializers.ModelSerializer):
    created_by = serializers.SerializerMethodField()
    last_execution = serializers.SerializerMethodField()
    unit = serializers.SerializerMethodField()
    data = serializers.SerializerMethodField()

    def validate(self, data):
        widget_type = data.get('widget_type')
        group_by = data.get('group_by')

        widget_choices_map = {
            'host_availability': Widget.HOST_AVAILABILITY_GROUP_CHOICES,
            'cloud': Widget.CLOUD_GROUP_CHOICES,
            'infra_summary': Widget.INFRA_SUMMARY_CHOICES,
            'cloud_cost': Widget.CLOUD_COST_CHOICES,
            'alerts': Widget.ALERTS_CHOICES,
            'sustainability': Widget.SUSTAINABILITY_CHOICES,
            'metrices': Widget.METRICES_CHOICES,
            'device_by_os': Widget.DEVICE_BY_OS_TYPE_CHOICES
        }

        valid_choices = widget_choices_map.get(widget_type)
        if not valid_choices:
            raise serializers.ValidationError("Invalid widget_type: {}".format(widget_type))

        if group_by:
            if group_by not in dict(valid_choices):
                error_message = "Invalid group_by value for widget type '{}'."
                raise serializers.ValidationError(error_message.format(widget_type))
        return data

    def get_created_by(self, obj):
        if obj.created_by:
            return obj.created_by.get_full_name()

    def get_last_execution(self, obj):
        return obj.last_execution

    def get_unit(self, obj):
        widget_type = obj.widget_type
        if widget_type == 'sustainability':
            return 'TCO2e'
        elif widget_type == 'cloud_cost':
            return '$'
        else:
            return None

    def get_data(self, obj):
        if obj.data:
            return obj.data
        return []

    class Meta:
        model = Widget
        fields = '__all__'
