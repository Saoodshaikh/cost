# -*- coding: utf-8 -*-
from __future__ import unicode_literals

import logging

from private_cloud_cost.private_cost_plan.models import CostPricingPlans
from cloud.CloudService.models import ColoCloud, PrivateCloud, PrivateCloudResources
from rest.customer.serializers import PrivateCloudResourcesListSerializer, PrivateCloudResourcesSerializer
from .models import ResourcesPlanCosts, ResourcesPlans
from .serializers import ResourcesPlanCostDetailSerializer, ResourcesPlanListSerializer, ResourcesPlansSerializer
from rest.customer.views import AbstractNonMetaCustomerModelViewSet
from rest_framework import status
from rest_framework.response import Response
from rest_framework.authentication import SessionAuthentication, TokenAuthentication
from rest_framework.permissions import IsAuthenticated
from rest_framework.decorators import list_route
from django.db.models import Q
from django.db.models import Exists, OuterRef
from django.core.exceptions import ValidationError
from django.utils import timezone

logger = logging.getLogger(__name__)


def is_cost_plan_valid_combination(values):
    # valid combinations
    valid_combinations = {
        'CPU': ['All At One Price', 'CPU Only', 'CPU and Memory'],
        'Memory': ['All At One Price', 'Memory Only', 'CPU and Memory'],
        'Disk': ['All At One Price', 'Disk Only']
    }

    # Initialize flags to check if each type is covered or not
    cpu_covered = False
    memory_covered = False
    disk_covered = False
    cpu_plan_count = memory_plan_count = disk_plan_count = 0
    
    # Initialize a set to check for duplicate plan_types
    plan_types_set = set()

    try:
        # Iterate through the selected values to check if they match the valid combinations
        for value in values:
            plan_type = CostPricingPlans.objects.get(uuid=value.get('cost_plan'), is_active=True).plan_type
            
            # Check for duplicate plan_types
            if plan_type in plan_types_set:
                return "Please select only one cost plan for CPU, Memory and Disk."
            plan_types_set.add(plan_type)
            
            if plan_type in valid_combinations['CPU']:
                cpu_covered = True
                cpu_plan_count += 1
            if plan_type in valid_combinations['Memory']:
                memory_covered = True
                memory_plan_count += 1
            if plan_type in valid_combinations['Disk']:
                disk_covered = True
                disk_plan_count += 1
        
        if cpu_plan_count > 1 or memory_plan_count > 1 or disk_plan_count > 1:
            return "Please select only one cost plan for CPU, Memory and Disk."
        
        # Ensure all types are covered by at least one valid plan
        if cpu_covered and memory_covered and disk_covered:
            return True
        else:
            return "Please select the valid cost plans for CPU, Memory and Disk."
    except:
        return "Please select the valid cost plans for CPU, Memory and Disk."


class ResourcesPlansViewSet(AbstractNonMetaCustomerModelViewSet):
    authentication_classes = (SessionAuthentication, TokenAuthentication)
    permission_classes = (IsAuthenticated,)
    search_fields = ['resource_name', 'cloud_type', 'memory_size', 'storage_size']
    queryset = ResourcesPlans.objects.all()
    serializer_class = ResourcesPlansSerializer
    lookup_field = 'uuid'
    ordering = ('-created_date')
    
    def get_serializer_class(self):
        if self.action == 'list':
            return ResourcesPlanListSerializer
        if self.action == 'retrieve':
            return ResourcesPlanCostDetailSerializer
        return ResourcesPlansSerializer

    def get_queryset(self):
        cloud_type = self.request.GET.get('cloud_type', None)
        is_active = self.request.GET.get('is_active', None)
        cost_type = self.request.GET.get('cost_type', None)
        cost_plan = self.request.GET.get('cost_plan', None)
        regions = self.request.GET.getlist('region', [])
        datacenters = self.request.GET.getlist('datacenters', [])
        
        query = self.queryset.filter(customer=self.request.user.org, is_master=True)
        
        if cloud_type and cloud_type != "":
            query = query.filter(cloud_type=cloud_type)
        if cost_type and cost_type != "":
            query = query.filter(cost_type=cost_type)
        if is_active and is_active != "":
            query = query.filter(is_active=is_active)
        if regions and regions != ['']:
            query = query.filter(regions__contains=regions)
        if datacenters and datacenters != ['']:
            query = query.filter(datacenters__contains=datacenters)
            
        # To filter based on the cost plan
        if cost_plan and cost_plan != "":
            query = query.annotate(
                has_resource_plan_cost=Exists(
                    ResourcesPlanCosts.objects.filter(
                        resource_plan_id=OuterRef('id'),
                        cost_plan__uuid=cost_plan
                    )
                )
            ).filter(has_resource_plan_cost=True)
        
        # To filter based on the cpu and memory config ranges
        filter_ranges = {
            'cpu_size__gte': self.request.GET.get('cpu_size_min'),
            'cpu_size__lte': self.request.GET.get('cpu_size_max'),
            'memory_size__gte': self.request.GET.get('memory_size_min'),
            'memory_size__lte': self.request.GET.get('memory_size_max'),
        }
        # Get memory unit or default to MB
        memory_unit = self.request.GET.get('memory_unit', 'MB')
        
        filter_ranges = {key: value for key, value in filter_ranges.items() if value is not None and value is not ""}

        if filter_ranges:
            if memory_unit == "MB":
                query_mb = query.filter(memory_unit=memory_unit, **filter_ranges)
                # Convert memory sizes for GB comparison
                if 'memory_size__lte' in filter_ranges:
                    filter_ranges['memory_size__lte'] = int(filter_ranges['memory_size__lte']) / 1024
                if 'memory_size__gte' in filter_ranges:
                    filter_ranges['memory_size__gte'] = int(filter_ranges['memory_size__gte']) / 1024
                query_gb = query.filter(memory_unit="GB", **filter_ranges)
            if memory_unit == "GB":
                query_gb = query.filter(memory_unit=memory_unit, **filter_ranges)
                # Convert memory sizes for MB comparison
                if 'memory_size__lte' in filter_ranges:
                    filter_ranges['memory_size__lte'] = int(filter_ranges['memory_size__lte']) * 1024
                if 'memory_size__gte' in filter_ranges:
                    filter_ranges['memory_size__gte'] = int(filter_ranges['memory_size__gte']) * 1024
                query_mb = query.filter(memory_unit="MB", **filter_ranges)
            if memory_unit == "TB":
                query_gb = query.filter(memory_unit=memory_unit, **filter_ranges)
                # Convert memory sizes for MB comparison
                if 'memory_size__lte' in filter_ranges:
                    filter_ranges['memory_size__lte'] = int(filter_ranges['memory_size__lte']) * 1024 * 1024
                if 'memory_size__gte' in filter_ranges:
                    filter_ranges['memory_size__gte'] = int(filter_ranges['memory_size__gte']) * 1024 * 1024
                query_mb = query.filter(memory_unit="MB", **filter_ranges)
                
            query = query_mb | query_gb
        return query

    def create(self, request, *args, **kwargs):
        if hasattr(request.data, '_mutable'):
            request.data._mutable = True
        request.data['customer'] = self.request.user.org.id
            
        # Define the required keys
        required_keys = ['customer', 'resource_name', 'cloud_types', 'cpu_size', 'cpu_customization', 'disk_type',
                  'memory_size', 'memory_customization', 'storage_size', 'storage_unit', 'cost_type',
                  'storage_customization', 'allow_multiple_disk', 'cost_plans_list', 'price_unit', 'is_active',
                  'regions', 'datacenters']
        
        missing_keys = [key for key in required_keys if key not in request.data]
        if missing_keys:
            return Response({"msg":"Missing required keys: %s" % ', '.join(missing_keys)}, status=status.HTTP_400_BAD_REQUEST)
            
        request.data['created_user'] = request.user.get_full_name()
        request.data['modified_user'] = request.user.get_full_name()
        regions = request.data.get('regions', [])
        datacenters = request.data.get('datacenters', [])

        # cost_plans_list = [{"cost_plan": "uuid-1"}, {"cost_plan": "uuid-2"}, {"cost_plan": "uuid-3"}]
        # cloud_types = [{"cloud": "Nutanix"}, {"cloud": "VMware"}, {"cloud": "VMware"}]
        cost_plans_list = request.data.pop('cost_plans_list')
        cloud_types = request.data.pop('cloud_types')
        
        cost_plan_valid = is_cost_plan_valid_combination(cost_plans_list)
        
        if cost_plan_valid == True:
            for cloud in cloud_types:
                request.data['cloud_type'] = cloud.get('cloud')
                serializer = ResourcesPlansSerializer(data=request.data)
                try:
                    if serializer.is_valid():
                        resource_plan = serializer.save()
                        
                        for cp in cost_plans_list:
                            cost_plan_obj = CostPricingPlans.objects.filter(uuid=cp.get('cost_plan'), is_active=True, is_master=True)
                            if cost_plan_obj.exists():
                                ResourcesPlanCosts.objects.update_or_create(resource_plan=resource_plan, cost_plan=cost_plan_obj[0])
                    else:
                        logger.error(serializer.errors)
                        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
                except ValidationError as e:
                    logger.error(e[0])
                    return Response({"msg": e[0]}, status=status.HTTP_400_BAD_REQUEST)

            return Response({'msg': 'success'}, status=status.HTTP_201_CREATED)
        else:
            logger.error(cost_plan_valid)
            return Response({"msg":cost_plan_valid}, status=status.HTTP_400_BAD_REQUEST)            

    def update(self, request, *args, **kwargs):
        if hasattr(request.data, '_mutable'):
            request.data._mutable = True
        
        cost_plans_list = []
        cost_plan_valid = True
        request.data['modified_user'] = request.user.get_full_name()
        request.data['customer'] = self.request.user.org.id
        cloud_types = self.request.data.get('cloud_types', [])
        
        # cost_plans_list = [{"cost_plan": "uuid-1"}, {"cost_plan": "uuid-2"}, {"cost_plan": "uuid-3"}]
        if 'cost_plans_list' in request.data:
            cost_plans_list = request.data.pop('cost_plans_list')
            cost_plan_valid = is_cost_plan_valid_combination(cost_plans_list)
        
        if cost_plan_valid == True: 
            try:
                resource_plan = self.get_object()
                
                resource_plan_data = ResourcesPlansSerializer(resource_plan).data
                resource_plan_data.pop('uuid')
                resource_plan_data.pop('id')
                resource_plan_data['is_master'] = False
                
                original_created_date = resource_plan_data.get('created_date')
                original_modified_date = resource_plan_data.get('modified_date')
        
                resource_plan_data['plan_mapping_uuid'] = resource_plan_data.get('plan_mapping_uuid')
                resource_plan_data['created_user'] = resource_plan_data.get('created_user')
                resource_plan_data['modified_user'] = resource_plan_data.get('modified_user')
                
                if len(cloud_types) > 0:
                    cloud_types = request.data.pop('cloud_types') # always it will be single object only
                    for cloud in cloud_types:
                        request.data['cloud_type'] = cloud.get('cloud')
                        
                present_cost_plans = ResourcesPlanCosts.objects.filter(resource_plan=resource_plan)
                                    
                # Keep the current dataset as a backup copy
                backup_serializer = ResourcesPlansSerializer(data=resource_plan_data)
                if backup_serializer.is_valid():
                    backup_instance = backup_serializer.save()
                    # Update the created_date after saving the backup instance
                    backup_instance.created_date = original_created_date
                    backup_instance.modified_date = original_modified_date
                    backup_instance.save()
                    # previous cost plan create one more
                    for cp in present_cost_plans:
                            ResourcesPlanCosts.objects.update_or_create(resource_plan=backup_instance, cost_plan=cp.cost_plan,
                                                                        is_active=False, removed_at=timezone.now(),
                                                                        created_date=original_created_date, modified_date=original_modified_date)
                else:
                    logger.error(backup_serializer.errors)
                    return Response(backup_serializer.errors, status=status.HTTP_400_BAD_REQUEST)

                # updating the master record
                serializer = ResourcesPlansSerializer(resource_plan, data=request.data, partial=True)
                try:
                    if serializer.is_valid():
                        instance = serializer.save()
                        instance.created_date = timezone.now()
                        instance.created_date = timezone.now()
                        instance.save()
                        # delete all cost plan and add new plans again
                        ResourcesPlanCosts.objects.filter(resource_plan=instance).delete()

                        if len(cost_plans_list) > 0:
                            for cp in cost_plans_list:
                                cost_plan_obj = CostPricingPlans.objects.filter(uuid=cp.get('cost_plan'), is_active=True, is_master=True)
                                if cost_plan_obj.exists():
                                    ResourcesPlanCosts.objects.update_or_create(resource_plan=instance, cost_plan=cost_plan_obj[0])
                        else:
                            for cp in present_cost_plans:
                                ResourcesPlanCosts.objects.update_or_create(resource_plan=instance, cost_plan=cp.cost_plan,
                                                                        is_active=False, removed_at=timezone.now())
                
                    else:
                        logger.error(serializer.errors)
                        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
                except ValidationError as e:
                    logger.error(e[0])
                    return Response({"msg":e[0]}, status=status.HTTP_400_BAD_REQUEST)
                
            except Exception as e:
                logger.error("Exception while fetching: {}".format(str(e)))
                return Response({"msg":"Exception while fetching: {}".format(str(e))}, status=status.HTTP_400_BAD_REQUEST)
        else:
            logger.error(cost_plan_valid)
            return Response({"msg":cost_plan_valid}, status=status.HTTP_400_BAD_REQUEST)
        return Response({'msg': 'success'}, status=status.HTTP_200_OK)

    def destroy(self, request, *args, **kwargs):
        try:
            instance = self.get_object()      
            if instance.lock_plan:
                logger.error("Resource plan is locked, cannot delete it")
                return Response({"msg":"Resource plan is locked, cannot delete it"}, status=status.HTTP_400_BAD_REQUEST)
            
            private_clouds = PrivateCloudResources.objects.filter(resource=instance, customer=self.request.user.org)
            if not private_clouds.exists():
                plan_mapping_uuid = instance.plan_mapping_uuid
                self.perform_destroy(instance)
                ResourcesPlans.objects.filter(plan_mapping_uuid=plan_mapping_uuid).delete()
            else:
                logger.error("Exception while deleting : Resource plan is being using in the private clouds")
                return Response({"msg":"Resource plan is currently using in the private clouds and cannot be deleted"}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            logger.error("Exception while deleting: %s" % str(e))
            return Response({"msg":"Exception while deleting: %s" % str(e)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(status=status.HTTP_204_NO_CONTENT)
    
    @list_route(methods=['GET'])
    def multi_delete(self, request, *args, **kwargs):
        uuids = self.request.query_params.getlist('uuid')
        try:
            qs = self.get_queryset().filter(uuid__in=uuids)
            if qs:
                for i in qs:
                    private_clouds = PrivateCloudResources.objects.filter(resource__id=i.id, customer=self.request.user.org)
                    if not private_clouds.exists():
                        plan_mapping_uuid = i.plan_mapping_uuid
                        i.delete()
                        ResourcesPlans.objects.filter(plan_mapping_uuid=plan_mapping_uuid).delete()
                    else:
                        logger.error("Resource plan %s is currently using in the private clouds and cannot be deleted" % i.resource_name)
                        return Response({"msg":"Resource plan %s is currently using in the private clouds and cannot be deleted" % i.resource_name}, status=status.HTTP_400_BAD_REQUEST)            
                return Response({'status': "Success"}, status=status.HTTP_200_OK)
            return Response({'status': "No records found to delete"}, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({'status': "Failed", "error": str(e)}, status=status.HTTP_400_BAD_REQUEST)
    
    @list_route(methods=['GET'])
    def resource_plan_history(self, request, *args, **kwargs):
        try:
            instance = self.queryset.get(customer=self.request.user.org, uuid=request.GET['uuid'])
            qs = self.queryset.filter(customer=self.request.user.org).filter(plan_mapping_uuid=instance.plan_mapping_uuid).order_by('-created_date')
            query = ResourcesPlanListSerializer(qs, many=True).data
            return Response(query, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({'status': "Failed", "error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @list_route(methods=['GET'])
    def private_cloud_resource_plan(self, request, *args, **kwargs):
        try:
            instance = self.queryset.get(customer=self.request.user.org, uuid=request.GET['uuid'])
            regions = instance.regions
            datacenters = instance.datacenters

            platform_types = [
                'Custom', 'VMware', 'vCloud Director', 'ESXi', 'OpenStack', 
                'Hyperv', 'Nutanix', 'Proxmox', 'G3 KVM', 'United Private Cloud vCenter'
            ]
            
            def get_private_cloud_data(platform_type, cloud_type):
                base_filter = Q(colocation_cloud__location__in=regions) & Q(colocation_cloud__name__in=datacenters)
                if cloud_type:
                    if cloud_type in ['United Private Cloud vCenter', 'VMware']:
                        base_filter &= Q(platform_type=cloud_type) & Q(is_managed=True)
                    else:
                        base_filter &= Q(platform_type=cloud_type)
                return PrivateCloud.objects.filter(base_filter).values('name', 'uuid')

            private_cloud_data = []
            for platform_type in platform_types:
                private_cloud_data.extend(get_private_cloud_data(platform_type, instance.cloud_type))

            if not private_cloud_data:
                return Response({'status': "Failed", "error": "Private Cloud Accounts not available"}, status=status.HTTP_404_NOT_FOUND)

            seen = set()
            unique_private_cloud_data = []
            for pc in private_cloud_data:
                pc_tuple = (pc['name'], pc['uuid'])
                if pc_tuple not in seen:
                    unique_private_cloud_data.append({"name": pc['name'], "uuid": pc['uuid']})
                    seen.add(pc_tuple)

            return Response({'status': "Success", "data": unique_private_cloud_data}, status=status.HTTP_200_OK)
        
        except PrivateCloud.DoesNotExist:
            return Response({'status': "Failed", "error": "Private cloud not found for the given UUID"}, status=status.HTTP_404_NOT_FOUND)
        
        except Exception as e:
            return Response({'status': "Failed", "error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

class PrivateCloudResourcesViewSet(AbstractNonMetaCustomerModelViewSet):
    authentication_classes = (SessionAuthentication, TokenAuthentication)
    permission_classes = (IsAuthenticated,)
    queryset = PrivateCloudResources.objects.all()
    serializer_class = PrivateCloudResourcesSerializer
    lookup_field = 'uuid'
    ordering = ('-created_date')
    
    def get_serializer_class(self):
        if self.action == 'list':
            return PrivateCloudResourcesListSerializer
        if self.action == 'retrieve':
            return PrivateCloudResourcesListSerializer
        return PrivateCloudResourcesSerializer

    def get_queryset(self):
        resource = self.request.GET.get('resource', None)
        query = self.queryset.filter(customer=self.request.user.org, is_master=True).exclude(private_cloud=None)
        if resource and resource != "":
            query = query.filter(resource__uuid=resource)
            
        return query

    def create(self, request, *args, **kwargs):
        if hasattr(request.data, '_mutable'):
            request.data._mutable = True
        request.data['customer'] = self.request.user.org.id
            
        # Define the required keys
        required_keys = ['customer', 'resource', 'private_cloud_list']
        
        missing_keys = [key for key in required_keys if key not in request.data]
        if missing_keys:
            return Response({"msg":"Missing required keys: %s" % ', '.join(missing_keys)}, status=status.HTTP_400_BAD_REQUEST)
            
        request.data['created_user'] = request.user.get_full_name()
        request.data['modified_user'] = request.user.get_full_name()
        
        # private_cloud_list = [{"private_cloud": "uuid-1"}, {"private_cloud": "uuid-2"}, {"private_cloud": "uuid-3"}]
        private_cloud_list = request.data.pop('private_cloud_list')
        request.data['resource'] = ResourcesPlans.objects.get(uuid=request.data['resource']).id
        
        for cloud in private_cloud_list:
            request.data['private_cloud'] = PrivateCloud.objects.get(uuid=cloud.get('private_cloud')).id
            
            serializer = PrivateCloudResourcesSerializer(data=request.data)
            try:
                if serializer.is_valid():
                    serializer.save()
                else:
                    logger.error(serializer.errors)
                    return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
            except ValidationError as e:
                logger.error(e[0])
                return Response({"msg":e[0]}, status=status.HTTP_400_BAD_REQUEST)

        return Response({'msg': 'success'}, status=status.HTTP_201_CREATED)

    def update(self, request, *args, **kwargs):
        if hasattr(request.data, '_mutable'):
            request.data._mutable = True
            
        request.data['modified_user'] = request.user.get_full_name()
        request.data['customer'] = self.request.user.org.id
        
        try:
            resource_pc = self.get_object()
            
            resource_pc_data = PrivateCloudResourcesSerializer(resource_pc).data
            resource_pc_data.pop('uuid')
            resource_pc_data.pop('id')
            resource_pc_data['is_master'] = False
                
            original_created_date = resource_pc_data.get('created_date')
            original_modified_date = resource_pc_data.get('modified_date')
        
            resource_pc_data['resource_mapping_uuid'] = resource_pc_data.get('resource_mapping_uuid')
            resource_pc_data['created_user'] = resource_pc_data.get('created_user')
            resource_pc_data['modified_user'] = resource_pc_data.get('modified_user')
            
            try:
                # Keep the current dataset as a backup copy
                backup_serializer = PrivateCloudResourcesSerializer(data=resource_pc_data)
                if backup_serializer.is_valid():
                    backup_instance = backup_serializer.save()
                    # Update the created_date after saving the backup instance
                    backup_instance.created_date = original_created_date
                    backup_instance.modified_date = original_modified_date
                    backup_instance.save()
                else:
                    logger.error(backup_serializer.errors)
                    return Response(backup_serializer.errors, status=status.HTTP_400_BAD_REQUEST)
                
                serializer = PrivateCloudResourcesSerializer(resource_pc, data=request.data, partial=True)
                
                if serializer.is_valid():
                    instance = serializer.save()
                    if "is_active" in request.data and request.data['is_active'] is True:
                        instance.assign_to_cloud()
                    if "is_active" in request.data and request.data['is_active'] is False:
                        instance.remove_from_cloud()
                        
                    instance.created_date = timezone.now()
                    instance.created_date = timezone.now()
                    instance.save()
                else:
                    logger.error(serializer.errors)
                    return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
            except ValidationError as e:
                logger.error(e[0])
                return Response({"msg":e[0]}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            logger.error("Exception while fetching: {}".format(str(e)))
            return Response({"msg":"Exception while fetching: {}".format(str(e))}, status=status.HTTP_400_BAD_REQUEST)
        
        return Response({'msg': 'success'}, status=status.HTTP_200_OK)

    def destroy(self, request, *args, **kwargs):
        try:
            instance = self.get_object()
            # From the deleted date this resource plan will not be using in calculating the cost.
            resource_mapping_uuid = instance.resource_mapping_uuid
            self.perform_destroy(instance)
            PrivateCloudResources.objects.filter(resource_mapping_uuid=resource_mapping_uuid).delete()
        except Exception as e:
            logger.error("Exception while deleting: %s" % str(e))
            return Response({"msg":"Exception while deleting: %s" % str(e)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(status=status.HTTP_204_NO_CONTENT)

    @list_route(methods=['GET'])
    def private_cloud_plan_history(self, request, *args, **kwargs):
        try:
            instance = self.queryset.get(customer=self.request.user.org, uuid=request.GET['uuid'])
            qs = self.queryset.filter(customer=self.request.user.org).filter(resource_mapping_uuid=instance.resource_mapping_uuid).order_by('-created_date')
            query = PrivateCloudResourcesListSerializer(qs, many=True).data
            return Response(query, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({'status': "Failed", "error": str(e)}, status=status.HTTP_400_BAD_REQUEST)
