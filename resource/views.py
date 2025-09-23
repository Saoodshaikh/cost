from django.shortcuts import render
from rest_framework import viewsets
from .models import ResourceCostModel, ResourceModel
from .serializer import ResourceCostSerializer, ResourceModelSerializer

# Create your views here.

class ResourcePlanViewset(viewsets.ModelViewSet):
    queryset = ResourceModel
    serializer_class = 
