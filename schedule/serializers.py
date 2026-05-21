from rest_framework import serializers
from .models import OperationDelay


class OperationDelaySerializer(serializers.ModelSerializer):
    class Meta:
        model = OperationDelay
        fields = [
            'id', 'uuid', 'customer', 'vehicle', 'shift',
            'reason', 'delay_duration', 'reported_by',
            'is_active', 'created_at', 'updated_at'
        ]
        read_only_fields = ['uuid', 'created_at', 'updated_at']

    def validate_vehicle(self, value):
        if not value or not value.strip():
            raise serializers.ValidationError("Vehicle cannot be null or empty.")
        return value.strip()

    def validate_shift(self, value):
        if not value or not value.strip():
            raise serializers.ValidationError("Shift cannot be null or empty.")
        return value.strip()


class OperationDelayListSerializer(serializers.ModelSerializer):
    reported_by_name = serializers.SerializerMethodField()

    class Meta:
        model = OperationDelay
        fields = [
            'id', 'uuid', 'customer', 'vehicle', 'shift',
            'reason', 'delay_duration', 'reported_by',
            'reported_by_name', 'is_active', 'created_at', 'updated_at'
        ]

    def get_reported_by_name(self, obj):
        if obj.reported_by:
            return f"{obj.reported_by.first_name} {obj.reported_by.last_name}"
        return None
