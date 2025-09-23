from django.shortcuts import render
from .serializer import CostModelSerializer, CostPricingPlanSerializer, CostPricingPlanUpdatSerializer
from rest_framework import viewsets, status
from rest_framework.permissions import IsAuthenticated
from .models import CostModel
from rest_framework.response import Response
from django.core.exceptions import ValidationError
from django.utils import timezone
from rest_framework.decorators import action

class CostPlanViewset(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated]
    search_fields = ['plan_name', 'plan_description']
    queryset = CostModel.objects.all()
    serializer_class = CostModelSerializer
    lookup_field = 'uuid'
    ordering = '-created_at'

    def get_serializer_class(self):
        if self.action == 'list':
            return CostPricingPlanSerializer
        return CostModelSerializer
    
    def get_queryset(self):
        queryset = CostModel.objects.filter(customer=self.request.user.org)

        filter_map = {
            'plan_type': self.request.query_params.get('plan_type', None),
            'price_unit': self.request.query_params.get('price_unit', None),
            'is_active': self.request.query_params.get('is_active'),
            'price_allocation': self.request.query_params.get('price_allocation'),
            'disk_type': self.request.query_params.get('disk_type')
        }

        filters = {k:v for k, v in filter_map.items() if v not in [None, ""]}
        qs = queryset.filter(**filters)

        region = self.request.query_params.getlist('region', [])
        if region and region != ['']:
            qs = qs.filter(regions_overlap=region)

        datacenter = self.request.query_params.get('datacenter', None)
        if datacenter and datacenter != ['']:
            qs = qs.filter(datacenter_overlap=datacenter)

        return qs
    
    def create(self, request, *args, **kwargs):
        print(self.request.user.id)
        data = request.data.copy()
        required_keys = ['plan_name', 'plan_description', 'regions', 'datacenter', 'plan_type', 'price_unit', 'price_allocation', 'unit_cost', 'disk_type']

        missing_key = [key for key in required_keys if key not in request.data]
        if missing_key:
            return Response("Request should be have all required fields")
        print(request.data['customer'], self.request.user.org.id)
        request.data['customer'] = self.request.user.org.id
        request.data['created_by'] = request.user.get_full_name()
        request.data['modified_by'] = request.user.get_full_name()
        serializer = CostModelSerializer(data=request.data, context= {'request':request})
        
        try:
            if serializer.is_valid():
                serializer.save()
            else:
                return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except ValidationError as e:
            return Response({'msg':e[0]}, status=status.HTTP_400_BAD_REQUEST)
        return Response({'msg':'success'}, status=status.HTTP_201_CREATED)
    
    def update(self, request, *args, **kwargs):
        try:
            data = request.data.copy()
            data['customer'] = request.user.org.id
            data['modified_user'] = request.user.get_full_name()
            data['updated_at'] = timezone.now()
            data.pop('created_at', None) 

            # Get current object
            cloud_cost_plan = self.get_object()
            print(cloud_cost_plan, 'lllllllllllllllllllllll')


            cloud_cost_plan_data = CostModelSerializer(cloud_cost_plan).data
            print(cloud_cost_plan_data, 'plplplppp')
            cloud_cost_plan_data.pop('uuid', None)
            cloud_cost_plan_data.pop('id', None)
            cloud_cost_plan_data['is_master'] = False

            # Keep original dates
            original_created_date = cloud_cost_plan_data.get('created_at')
            original_modified_date = cloud_cost_plan_data.get('updated_at')

            backup_serializer = CostModelSerializer(data=cloud_cost_plan_data)
            if backup_serializer.is_valid():
                backup = backup_serializer.save()
                backup.created_at = original_created_date
                backup.updated_at = original_modified_date
                backup.save()
            else:
                return Response(
                    {"errors": backup_serializer.errors},
                    status=status.HTTP_400_BAD_REQUEST
                )

            serializer = CostPricingPlanUpdatSerializer(
                cloud_cost_plan, data=data, partial=True
            )
            if serializer.is_valid():
                instance = serializer.save()
                instance.updated_at = data['updated_at']
                instance.save()
            else:
                return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

            return Response({'msg': 'success'}, status=status.HTTP_200_OK)

        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)

    
    def destroy(self, request, *args, **kwargs):
        data = self.get_object()
        print(data)
        resource_plan = CostModel.objects.filter(cost_plan=data)
        if not resource_plan.exists():
            cost_plan_uuid = data.plan_mapping_uuid
            self.perform_destroy(cost_plan_uuid)
            CostModel.objects.filter(plan_mapping_uuid=cost_plan_uuid).delete()
        else:
            return Response({"msg":"Cost plan is currently used in the resource plan and cannot be deleted"}, status=status.HTTP_400_BAD_REQUEST)
        

    @action(detail=False, methods=['get'], url_path='cost-plan-hostory')
    def cost_plan_history(self, request):
        uuid = request.query_params.get('uuid')
        if not uuid:
            return Response({'Error':'UUID is required'}, status=status.HTTP_400_BAD_REQUEST)
        
        instance = self.queryset.get(customer=self.request.user.org, uuid=uuid)
        qs = self.queryset.filter(customer=self.request.user.org, plan_mapping_uuid=instance.plan_mapping_uuid).order_by('-created_at')
        serializer = CostPricingPlanSerializer(qs, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)
    
    @action(detail=False, methods=['get'], url_path='datacenter-by-region')
    def get_datacenter_by_region(self, request):
        region_list = self.request.query_params.getlist('region', '')
        datacenters = []
        for region in region_list:
            dc = COlocloud.objects.filter(customer=self.request.user.org, location=region_list)
            if dc.exist():
                datacenters.append({
                    'region': region,
                    'datacenter':[dc.name for dc in dc]
                })
            else:
                datacenters.append({
                    'region': region,
                    'datacenter':[]
                })
        return Response(datacenters)


            


            




                                                         
           
        

        