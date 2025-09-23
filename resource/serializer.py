# -*- coding: utf-8 -*-
from __future__ import unicode_literals
from __future__ import absolute_import

from .models import *
from rest_framework import serializers
from private_cloud_cost.private_cost_plan.serializers import CostPricingPlansSerializer
from cloud.CloudService.models import PrivateCloudResources


class ResourcesPlanCostsSerializer(serializers.ModelSerializer):
    """A serializer class for serializing the ResourcesPlanCosts data"""
    cost_plan = CostPricingPlansSerializer(read_only=True)
    class Meta:
        model = ResourcesPlanCosts
        fields = ['uuid', 'resource_plan', 'cost_plan', 'is_active']


class ResourcesPlansSerializer(serializers.ModelSerializer):
    """A serializer class for serializing the ResourcesPlans data"""

    class Meta:
        model = ResourcesPlans
        fields = '__all__'


class ResourcesPlanListSerializer(serializers.ModelSerializer):
    """A serializer class for serializing the ResourcesPlans data"""
    # Nested serializer to include related ResourcesPlanCosts
    cost_plans_list = serializers.SerializerMethodField()
    unit_vice_cost = serializers.SerializerMethodField()
    assigned_clouds_list = serializers.SerializerMethodField()
    
    class Meta:
        model = ResourcesPlans
        fields = ['id', 'uuid', 'customer', 'resource_name', 'cloud_type', 'cpu_size', 'cpu_customization',
                  'memory_size', 'memory_unit', 'memory_customization', 'storage_size', 'storage_unit', 'cost_type',
                  'storage_customization', 'allow_multiple_disk', 'cost_plans_list', 'price_unit', 'is_active',
                  'lock_plan', 'created_date', 'modified_date', 'created_user', 'modified_user', 'unit_vice_cost',
                  'plan_mapping_uuid', 'disk_type', 'regions', 'is_master', 'assigned_clouds_list', 'datacenters']
        
    def get_cost_plans_list(self, obj):
        return [{'cost_plan': cp.cost_plan.uuid, 'plan_name': cp.cost_plan.plan_name} for cp in ResourcesPlanCosts.objects.filter(resource_plan=obj)]
    
    def get_assigned_clouds_list(self, obj):
        assigned_clouds = []
        for pc in PrivateCloudResources.objects.filter(resource=obj):
            if pc.private_cloud:
                assigned_clouds.append({
                    'private_cloud': pc.private_cloud.uuid, 
                    'account_name': pc.private_cloud.name,
                    'resource_mapping_uuid': pc.resource_mapping_uuid
            })
        return assigned_clouds
    
    def get_unit_vice_cost(self, obj):
        costs = ResourcesPlanCosts.objects.filter(resource_plan=obj)
        
        unit_cost = 0
        for cost in costs:           
            resource_unit_cost = calculate_unit_price(cost.cost_plan.unit_cost_price, cost.cost_plan.price_unit, cost.resource_plan.price_unit)
            if cost.cost_plan.plan_type == "All At One Price":
                # total 3 resources - cpu, memory, storage, multiply by number of devices of each
                resource_unit_cost = resource_unit_cost * obj.cpu_size + resource_unit_cost * obj.memory_size + resource_unit_cost * obj.storage_size
            if cost.cost_plan.plan_type == "CPU and Memory":
                # total 2 resources - cpu, memory,  multiply by number of devices of each
                resource_unit_cost = resource_unit_cost * obj.cpu_size + resource_unit_cost * obj.memory_size
            if cost.cost_plan.plan_type == "CPU Only":
                # total 1 resource - cpu,  multiply by number of devices of cpu
                resource_unit_cost = resource_unit_cost * obj.cpu_size
            if cost.cost_plan.plan_type == "Memory Only":
                # total 1 resource - memory,  multiply by number of devices of memory
                resource_unit_cost = resource_unit_cost *  obj.memory_size
            if cost.cost_plan.plan_type == "Disk Only":
                # total 1 resource - disk,  multiply by number of devices of disk
                resource_unit_cost = resource_unit_cost * obj.storage_size
            
            if obj.storage_unit == "TB":
                resource_unit_cost = resource_unit_cost * 1024  # Calculate the cost for TB unit
                
            unit_cost = unit_cost + resource_unit_cost
            
        return round(unit_cost, 2)
    

class ResourcesPlanCostDetailSerializer(ResourcesPlanListSerializer):
    """A serializer class that inherits from ResourcesPlanListSerializer and modifies the cost_plans_list field."""

    def get_cost_plans_list(self, obj):
        # Override to return only the cost_plan UUID
        return [{'cost_plan': cp.cost_plan.uuid} for cp in ResourcesPlanCosts.objects.filter(resource_plan=obj)]
    
    
def calculate_unit_price(cost_price, cost_price_unit, required_price_unit):
    cost_amount = 0
    
    # Conversion time factors
    conversion_factors = {
        'Minute': 1,
        'Hourly': 60,
        'Daily': 60 * 24,
        'Monthly': 60 * 24 * 30,  # Assuming 30 days in a month
        'Yearly': 60 * 24 * 365,  # Assuming 365 days in a year
        '2 Year': 60 * 24 * 365 * 2,  # Assuming 365 days in a year
        '3 Year': 60 * 24 * 365 * 3,  # Assuming 365 days in a year
        '4 Year': 60 * 24 * 365 * 4,  # Assuming 365 days in a year
        '5 Year': 60 * 24 * 365 * 5,  # Assuming 365 days in a year
        '10 Year': 60 * 24 * 365 * 10  # Assuming 365 days in a year
    }

    # Convert cost_price to a per-minute cost
    if cost_price_unit in conversion_factors:
        cost_per_minute = cost_price / conversion_factors[cost_price_unit]
    else:
        pass
    
    # Convert the per-minute cost to the required price unit
    if required_price_unit in conversion_factors:
        cost_amount = cost_per_minute * conversion_factors[required_price_unit]
    else:
        pass
    
    return round(cost_amount, 2)


class ResourcesPlanSnapshotSerializer(serializers.ModelSerializer):
    """A serializer class for serializing the ResourcesPlans snapshot data"""
    
    class Meta:
        model = ResourcesPlans
        fields = ['id', 'uuid', 'resource_name', 'cloud_type', 'cost_type']
