# -*- coding: utf-8 -*-
#
# Copyright (C) 2013-2017 UnitedLayer, LLC.
#
# All Rights Reserved.

from __future__ import absolute_import
from __future__ import unicode_literals

import json, ast
from rest_framework import serializers
from integ.schedule.models import MaintenanceSchedules, Infrastructure
from integ.schedule.utils import format_schedule_end, format_schedule_start
from rest.core.fields import ColoCloudRelatedField
from app.common.serializers import MonitoringFieldSerializer
from integ.zabbix.api import TRIGGER_QUERY_PARAMS
from app.common.utils import Device

class InfrastructureSerializer(serializers.ModelSerializer):
    device_list = serializers.SerializerMethodField()
    triggers = serializers.SerializerMethodField()
    
    def get_device_list(self, obj):
        device_objects = []
        if obj.device_list:
            for item_str in obj.device_list:
                try:
                    device_objects.append(ast.literal_eval(item_str))
                except (SyntaxError, ValueError) as e:
                    pass
        return device_objects
    
    def get_triggers(self, obj):
        triggers_objects = []
        if obj.triggers:
            for item_str in obj.triggers:
                try:
                    triggers_objects.append(ast.literal_eval(item_str))
                except (SyntaxError, ValueError) as e:
                    pass
        return triggers_objects
    
    class Meta:
        model = Infrastructure
        fields = '__all__'


class MaintenanceSchedulesSerializer(serializers.ModelSerializer):
    '''
        Maintenance Schedule Serializer
    '''
    tenant_name = serializers.SerializerMethodField()
    description = serializers.CharField(required=True)
    start_date = serializers.DateField(required=False)
    colo_cloud = ColoCloudRelatedField(required=False)
    infrastructure = serializers.SerializerMethodField()
    created_by_name = serializers.SerializerMethodField()
    schedule_start = serializers.SerializerMethodField()
    schedule_end = serializers.SerializerMethodField()
    device_list = serializers.SerializerMethodField()
    triggers = serializers.SerializerMethodField()
    filter_rule_meta = serializers.SerializerMethodField()

    def get_schedule_start(self, obj):
        return format_schedule_start(obj)

    def get_schedule_end(self, obj):
        return format_schedule_end(obj)

    def get_tenant_name(self, obj):
        if obj.tenant:
            return obj.tenant.name

    def get_infra_set(self, obj):
        infrastructure_set = obj.infrastructure_set.all()
        return infrastructure_set

    def get_device_list(self, obj):
        device_objects = []
        for infra in self.get_infra_set(obj):
            if infra.device_list:
                for item_str in infra.device_list:
                    try:
                        device_objects.append(ast.literal_eval(item_str))
                    except (SyntaxError, ValueError) as e:
                        pass
        return device_objects

    def get_triggers(self, obj):
        triggers_objects = []
        for infra in self.get_infra_set(obj):
            if infra.triggers:
                for item_str in infra.triggers:
                    try:
                        triggers_objects.append(ast.literal_eval(item_str))
                    except (SyntaxError, ValueError) as e:
                        pass
        return triggers_objects

    def get_filter_rule_meta(self, obj):
        try:
            rule_data = self.get_infra_set(obj).first()
            return rule_data.filter_rule_meta if rule_data else {}
        except Exception as e:
            return {}

    def get_infrastructure_data(self, obj):
        infrastructure = Infrastructure.objects.filter(maintenance=obj)
        serializer = InfrastructureSerializer(infrastructure, many=True)
        return serializer.data

    def get_infrastructure(self, obj):
        return self.get_infrastructure_data(obj)

    def get_created_by_name(self, obj):
        if obj.created_by:
            return obj.created_by.get_full_name()

    def save(self, *args, **kwargs):
        request = self.context.get('request')
        user = request.user
        tenant= request.data.get('tenant')

        if tenant:
            return super(MaintenanceSchedulesSerializer, self).save(customer=user.org, created_by=user, *args, **kwargs)
        
        return super(MaintenanceSchedulesSerializer, self).save(tenant=user.org, customer=user.org, created_by=user, *args, **kwargs)
        
    class Meta:
        model = MaintenanceSchedules
        fields = (
            'id', 'uuid', 'tenant', 'tenant_name', 'name', 'url', 'description', 'infrastructure_type', 'infrastructure',
            'status', 'maintenance_status', 'has_alerts', 'has_notification', 'has_auto_ticketing', 'correlate_all_alerts',
            'send_notification', 'send_before_window', 'send_after_window', 'user', 'user_group', 'user_and_user_group',
            'timezone', 'schedule_type', 'start_date', 'recurrence_start_time_hr', 'recurrence_start_time_min', 'end_date',
            'recurrence_end_time_hr', 'recurrence_end_time_min', 'ends_never', 'recurrence_pattern', 'daily_type', 'every_day_count',
            'weekday', 'monthly_type', 'every_month_count', 'every_custom_month_day', 'every_custom_month_weekday',
            'schedule_start_time_hr', 'schedule_start_time_min', 'schedule_end_time_hr', 'schedule_end_time_min',
            'colo_cloud', 'created_by', 'created_at', 'created_by_name', 'schedule_start', 'schedule_end', 'additional_email', 'notification_email',
            'filter_rule_meta', 'triggers', 'device_list'
        )


class NetworkDevicesListSerializer(serializers.Serializer):
    uuid = serializers.SerializerMethodField()
    name = serializers.SerializerMethodField()
    device_type = serializers.SerializerMethodField()

    class Meta:
        fields = ('uuid', 'name', 'device_type')

    def get_device_type(self, obj):
        device_type = getattr(obj, 'DEVICE_TYPE', None)
        return device_type

    def get_uuid(self,obj):
        return obj.d_uuid

    def get_name(self,obj):
        if hasattr(obj, 'd_name'):
            return obj.d_name
        return None
