from rest_framework import serializers
from .models import ResourceModel, ResourceCostModel

class ResourceModelSerializer(serializers.ModelSerializer):
    class Meta:
        model = ResourceModel
        fields = '__all__'

class ResourceCostSerializer(serializers.ModelSerializer):
    cost_plan = serializers.SerializerMethodField()

    class Meta:
        model = ResourceCostModel
        fields = '__all__'
    
