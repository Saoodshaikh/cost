from rest_framework import serializers
from .models import OperationalDelay


class OperationalDelaySerializer(serializers.ModelSerializer):
    vehicle = serializers.CharField(
        required=False, allow_null=True, allow_blank=True
    )
    shift = serializers.CharField(
        required=False, allow_null=True, allow_blank=True
    )
    shift_id = serializers.CharField(
        required=False, allow_null=True, allow_blank=True
    )

    class Meta:
        model = OperationalDelay
        exclude = ['created_at', 'updated_at']


class OperationalDelayListSerializer(serializers.ModelSerializer):
    class Meta:
        model = OperationalDelay
        fields = '__all__'
