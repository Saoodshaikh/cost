from rest_framework import serializers
from .models import CostModel


class CostModelSerializer(serializers.ModelSerializer):
    class Meta:
        model = CostModel
        # fields = '__all__'
        exclude = ['plan_mapping_uuid','created_at', 'updated_at']

class CostPricingPlanSerializer(serializers.ModelSerializer):
    class Meta:
        model = CostModel
        fields = '__all__'
    
class CostPricingPlanUpdatSerializer(serializers.ModelSerializer):
    class Meta:
        model = CostModel
        fields = ['uuid', 'customer', 'plan_name', 'plan_description', 'price_allocation', 'unit_cost', 'disk_type', 'is_active']
