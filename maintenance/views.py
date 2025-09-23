from django.shortcuts import render

# Create your views here.
# -*- coding: utf-8 -*-
from __future__ import unicode_literals
import json
import logging
from aiops.models.config import CustomerEventSource
from cloud.AWSAdapter.models import AWSAccount, AwsResourceType
from cloud.AWSAdapter.serializers import AwsResourceTypeWithCountSerializer
from cloud.AzureAdapter.models import AzureAccount, AzureGlobalLocations
from cloud.gcp.models import GCPAccount, GCPResource
from cloud.models import CloudProvider
from cloud.oci_cloud.models import OCIAccount
from custom_widget.utils import aws_resource_count_by_type, azure_resource_count_by_type, azure_tag, cost_by_service, device_by_os_type_data, device_by_os_version_data, gcp_resource_count_by_type, gcp_tag, oci_resource_count_by_type, oci_tag, private_tags, tag_device

logger = logging.getLogger(__name__)
from django.utils import timezone
from django.shortcuts import render
from app.task.response import TaskResponse
from cloud.CloudService.models import ColoCloud, PrivateCloud
from libraries.auditlog.models import LogEntry
from rest_framework.response import Response
from django.db.models import Case, When, F, IntegerField
from rest_framework import viewsets, status
from rest_framework.decorators import detail_route, list_route
from .models import Widget
from .serializers import WidgetSerializer
from .tasks import sync_task_widget_data
from cloud.AWSAdapter.utils import REGIONS
from custom_widget.oci_region import Region

class WidgetViewSet(viewsets.ModelViewSet):
    serializer_class = WidgetSerializer
    lookup_field = "uuid"
    search_fields = ['name', 'widget_type', 'group_by', 'created_at']

    def get_queryset(self):
        queryset = Widget.objects.filter(customer = self.request.user.org).order_by('-created_at')
        status = self.request.query_params.get('status')
        if status:
            queryset = queryset.filter(status=True)
            last_execution = timezone.now()
            queryset.update(last_execution = last_execution)
            
        # queryset = queryset.order_by('id')
        return queryset

    def create(self, request, *args, **kwargs):
        serializer = self.serializer_class(data=request.data)
        created_by = self.request.user
        request.data['customer'] = self.request.user.org.id
        if serializer.is_valid():
            instance = serializer.save(customer=self.request.user.org, created_by=created_by)
            changes = {
            'action': ['Created Widget'],
            }
    
            LogEntry.objects.log_create(
                instance,
                action=LogEntry.Action.CREATE,
                changes=json.dumps(changes),
            )
            return Response(instance.data, status=status.HTTP_201_CREATED)
        else:
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @detail_route(methods=['GET'])
    def toggle_feature(self, request, *args, **kwargs):
        obj = self.get_object()
        if obj.status == True:
            obj.status = False
            obj.save()
        else:
            obj.status = True
            obj.save()
        return Response({'status': obj.status,}, status=status.HTTP_200_OK)

    @list_route(methods=['get'])
    def get_cloud_details(self, request):
        try:
            public_cloud_models = ['AZURE', 'AWS', 'OCI', 'GCP']
            private_cloud_models = [choice[0] for choice in PrivateCloud.PLATFORM_TYPE]
            data = {
            'public_cloud_data': public_cloud_models,
            'private_cloud_data': private_cloud_models,
            }
            return Response(data, status=status.HTTP_200_OK)
        except Exception as e:
            logger.error(e)
            return []

    @list_route(methods=['get'])
    def sync_widget_data(self, request, *args, **kwargs):
        try:
            task = sync_task_widget_data.delay(request.user.org.id)
            return TaskResponse(task)
        except Exception as error:
            return Response({'error': error}, status=status.HTTP_400_BAD_REQUEST)

    @list_route(methods=['GET'])
    def get_postion(self, request):
        uuid = request.query_params.get('uuid')
        position = int(request.query_params.get('position', 1))
        widgets = Widget.objects.filter(customer=self.request.user.org)
        found_widget = widgets.filter(uuid=uuid).first()

        if found_widget:
            widgets.update(
                position=Case(
                    When(position__lt=position, then=F('position')),
                    When(position__gte=position, then=F('position') + 1),
                    default=F('position'),
                    output_field=IntegerField(),
                )
            )

            found_widget.position = position
            found_widget.save()

        widgets = widgets.order_by('position')
        for idx, widget in enumerate(widgets, start=1):
            widget.position = idx
            widget.save()

        return Response("Positions updated successfully.", status=status.HTTP_200_OK)

    
    @list_route(methods=['GET'])
    def group_by_selector(self, request):
        filter_data = request.query_params.get('group_by_selector')
        widget_name = request.query_params.get('widget_name')
        filter_cloud = request.query_params.getlist('filter_cloud')
        
        response = {}
        
        if widget_name in ['host_availability', 'infra_summary', 'sustainability'] and filter_data in ['device_type', 'status']:
            if widget_name == 'host_availability' and filter_data == 'device_type':
                device_types = ['Switch', 'Cabinet', 'Firewall', 'LoadBalancer', 'StorageDevice', 'MacDevice', 'BMServer', 'PDU', 'VM', 'CustomDevice',"Pod", 'Hypervisor']
            elif widget_name == 'host_availability' and filter_data == 'status':
                device_types = ['Up', 'Down' ,'Unknown']
            elif widget_name == 'infra_summary':
                device_types =['Switch', 'Firewall', 'Load Balancer', 'Storage Device', 'BMServer', 'PDU', 'Mac Device', 'Cabinet', 'Pod', 'Database Server','Other Devices','Hypervisors','VM']
            elif widget_name == 'sustainability':
                device_types = ['Switch', 'Firewall', 'Load Balancer', 'Storage Device', 'BMServer', 'Mac Device', 'Hypervisors', 'PDU']

            return Response(device_types, status=status.HTTP_200_OK)
        
        if widget_name in ['host_availability', 'infra_summary', 'alerts', 'sustainability'] and filter_data == 'datacenter':
            names = [item['name'] for item in ColoCloud.objects.filter(customer=request.user.org).values('name')]
            if widget_name == 'alerts':
                names.append('Other')
            return Response(names, status=status.HTTP_200_OK)

        if widget_name in ['host_availability', 'infra_summary', 'cloud_cost'] and filter_data == 'cloud_type':
            public_cloud_models = CloudProvider.objects.values_list('name', flat=True)
            private_cloud_models = [choice[0] for choice in PrivateCloud.PLATFORM_TYPE]
            if widget_name in ['infra_summary', 'cloud_cost']:
                return Response(public_cloud_models, status=status.HTTP_200_OK)
            return Response(list(public_cloud_models) + private_cloud_models, status=status.HTTP_200_OK)

        if widget_name in ['host_availability', 'cloud', 'infra_summary', 'sustainability'] and filter_data == 'tags':
            all_device_tags = list(tag_device(self.request.user.org).keys())
            cloud_tag = []

            public_clouds = ['OCI', 'GCP', 'Azure']
            private_clouds = ["ESXi", "OpenStack", "VMware", "United Private Cloud vCenter", "Custom", "vCloud Director", "Proxmox", "G3 KVM", "Hyperv", "Nutanix"]
            if any(cloud in public_clouds for cloud in filter_cloud):
                # Note: AWS will not have tags
                if 'OCI' in filter_cloud:
                    cloud_tag.extend(list(oci_tag(self.request.user.org).keys()))
                if 'GCP' in filter_cloud:
                    cloud_tag.extend(list(gcp_tag(self.request.user.org).keys()))
                if 'Azure' in filter_cloud or 'AZURE' in filter_cloud:
                    cloud_tag.extend(list(azure_tag(self.request.user.org).keys()))
            
            elif any(cloud in private_clouds for cloud in filter_cloud):
                cloud_tag = list(set(cloud_tag).union(tag for cloud in filter_cloud for tag in private_tags(self.request.user.org, [cloud]).keys()))
            
            elif isinstance(filter_cloud, list):
                for cloud_type in filter_cloud:
                    if cloud_type in public_clouds:
                        if cloud_type == 'OCI':
                            cloud_tag.extend(list(oci_tag(self.request.user.org).keys()))
                        elif cloud_type == 'GCP':
                            cloud_tag.extend(list(gcp_tag(self.request.user.org).keys()))
                        elif cloud_type == 'Azure' or cloud_type == 'AZURE':
                            cloud_tag.extend(list(azure_tag(self.request.user.org).keys()))
                    elif cloud_type in private_clouds:
                        cloud_tag.extend(private_tags(self.request.user.org, cloud_type).keys())

            if widget_name in ['host_availability', 'infra_summary']:
                response = all_device_tags
            elif widget_name == 'cloud':
                response = cloud_tag
            elif widget_name == 'sustainability':
                cloud_tag.extend(list(oci_tag(self.request.user.org).keys()))
                cloud_tag.extend(list(gcp_tag(self.request.user.org).keys()))
                cloud_tag.extend(list(azure_tag(self.request.user.org).keys()))
                cloud_tag.extend(private_tags(self.request.user.org, private_clouds).keys())
                response = cloud_tag

        if widget_name == 'cloud' and filter_data == 'locations':
            if filter_cloud not in ["all", [], None]:
                private_platform = set([str(location.colocation_cloud.location) for location in PrivateCloud.objects.filter(customer=request.user.org, platform_type__in=filter_cloud) if location.colocation_cloud is not None])
                return Response(private_platform, status=status.HTTP_200_OK)
            unique_locations = ColoCloud.objects.filter(customer=request.user.org).values_list('location', flat=True).distinct()
            return Response(list(unique_locations), status=status.HTTP_200_OK)

        if widget_name in ['cloud', 'cloud_cost'] and filter_data == 'regions':
            cloud_region_mappings = {
                'AZURE': [str(region.name) for region in AzureGlobalLocations.objects.all()],
                'AWS': [str(region['key']) for region in REGIONS],
                'OCI': [str(region['display']) for region in Region],
                'GCP': [str(region) for region in GCPResource.objects.filter(account__customer=self.request.user.org).exclude(region__isnull=True).exclude(region__exact="").values_list('region', flat=True).distinct()]
            }

            combined_regions = sum(cloud_region_mappings.values(), [])
            total_regions = list(set(combined_regions))
            response = []
            if filter_cloud not in ["all", [], None]:
                for cloud_key in filter_cloud:
                    if cloud_key in cloud_region_mappings:
                        response.extend(cloud_region_mappings[cloud_key])
            else:
                response = total_regions

            return Response(response, status=status.HTTP_200_OK)

        if widget_name == 'cloud' and filter_data == 'resource_types':
            cloud_data_mapping = {
                'AWS': aws_resource_count_by_type,
                'AZURE': azure_resource_count_by_type,
                'OCI': oci_resource_count_by_type,
                'GCP': gcp_resource_count_by_type
            }

            all_resources = []
            for cloud in filter_cloud:
                if cloud in cloud_data_mapping:
                    cloud_data = cloud_data_mapping[cloud](self.request.user.org)
                    for entry in cloud_data:
                        all_resources.append(entry["name"])

            return Response(all_resources, status=status.HTTP_200_OK)

        if widget_name == 'cloud_cost' and filter_data == 'account_name':
            account_models = [AWSAccount, AzureAccount, OCIAccount, GCPAccount]
            account_names = []
            for AccountModel in account_models:
                account_names.extend([str(name.name) for name in AccountModel.objects.filter(customer=self.request.user.org)])
            
            return Response(account_names , status=status.HTTP_200_OK)

        if widget_name == 'cloud_cost' and filter_data == 'service':
            services = set(inner_list.get('service') for item in cost_by_service(self.request.user.org) for sublist in item for inner_list in sublist)
            return Response(list(services), status=status.HTTP_200_OK)

        if widget_name == 'alerts':
            if filter_data == 'alert_source':
                source_data = [str(source) for source in CustomerEventSource.objects.filter(customer=self.request.user.org)]
                return Response(source_data, status=status.HTTP_200_OK)
            if filter_data == 'severity':
                return Response(['Critical', 'Warning', 'Information'], status=status.HTTP_200_OK)
            if filter_data == 'device_type':
                from aiops.models.event import Event
                device_type = Event.objects.exclude(device_type__isnull=True).exclude(device_type='').values_list('device_type', flat=True).distinct()
                return Response(device_type, status=status.HTTP_200_OK)
            if filter_data == 'status':
                return Response(['Open', 'Resolved'], status=status.HTTP_200_OK)
            if filter_data == 'cloud_type':
                private_cloud_models = [cloud.name for cloud in PrivateCloud.objects.filter(customer=self.request.user.org)]
                return Response(private_cloud_models, status=status.HTTP_200_OK)

        if widget_name == 'device_by_os' and filter_data == 'os_version':
            os_version_data = list(device_by_os_version_data(self.request.user.org, self.request.user).keys())
            return Response(os_version_data, status=status.HTTP_200_OK)

        if widget_name == 'device_by_os' and filter_data == 'os_type':
            os_type_data = list(device_by_os_type_data(self.request.user.org, self.request.user).keys())
            return Response( os_type_data, status=status.HTTP_200_OK)

        if widget_name == 'sustainability' and filter_data == 'cloud_type':
            cloud = [str(data) for data in PrivateCloud.objects.filter(customer=self.request.user.org)]
            cloud.append('AWS')
            return Response( cloud, status=status.HTTP_200_OK)

        return Response(response, status=status.HTTP_200_OK)
