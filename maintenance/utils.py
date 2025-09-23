import ast
import urllib
import logging
from cloud.gcp.serializers import GCPManagedResourceListSerializer, GCPResourceTypeWithCountSerializer
from cloud.oci_cloud.serializers import ManagedOCIAccountListSerializer, OCIResourceListSerializer, OCIResourceTypeWithCountSerializer
logger = logging.getLogger(__name__)
from django.db.models import F, Q, Max
from itertools import chain
from collections import Counter, defaultdict, OrderedDict
from hubservice.hub import OrgHub
from sustainability.models import AWSCo2UploadedFile, AWSEmissionData
from app.common.utils import EDate
from django.db.models import Sum
from cloud.AzureAdapter.ConnectionManager.connections import AzureConnection
from cloud.cloudbilling.utils import gcp_total_cost, oci_cost_by_service, oci_total_cost
from collections import OrderedDict, defaultdict
from aiops.constants import EventSeverity, EventStatus
from aiops.models.event import Event
from aiops.models.dedupdata import InboundDedupAlerts
from django.db.models import Count, Model
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ObjectDoesNotExist
from app.datacenter.models import Cabinet
from app.inventory.models import ( DatabaseServer, OperatingSystem, Server, Switch, Firewall ,LoadBalancer, BMServer, MacDevice, 
                                  StorageDevice, CustomDevice, PDU, Tag, VirtualMachine )
from cloud.AWSAdapter.models import AWSAccount, AwsResource, AwsResourceType, AwsVirtualMachine
from cloud.AWSAdapter.serializers import AwsResourceTypeWithCountSerializer, ManagedAwsResourceListSerializer
from cloud.AWSAdapter.utils import REGIONS
from custom_widget.oci_region import Region
from cloud.AzureAdapter.models import ( AzureAccount, AzureGlobalLocations, AzureResource, AzureResourceType, AzureVM)
from cloud.AzureAdapter.serializers import AzureResourceTypeWithCountSerializer, ManagedAzureResourceListSerializer
from cloud.CloudService.models import ColoCloud, GCPPublicCloudData, OCIPublicCloudData, PrivateCloud, PublicCloudData
from cloud.VmwareAdapter.models import VmwareVmMigration
from cloud.gcp.models import GCPAccount, GCPInstance, GCPResource, GCPResourceType, GCPVirtualMachines
from cloud.hyperv.models import HypervVM
from cloud.kubernetes.models import KubernetesPods
from cloud.oci_cloud.models import OCIAccount, OCIResource, OCIResourceType, OCIResourceVM
from cloud.openstack_app.models import OpenStackVmMigration
from cloud.proxmox.models import ProxmoxVM
from cloud.vcloud.models import VCloudVirtualMachines
from mtp.dashboardMixin import CABINET_VISIBLE_TO_CUSTOMER
from app.inventory.models import VirtualMachine as CustomVirtualMachine
from app.common.threads import DeviceHandler
from rest.customer.utils import (convert_to_megabytes, get_asset_stat, get_metric_cpu_memory_utilization_data, 
                                 get_interface_items, get_metric_cpu_memory_utilization_data_period, 
                                 get_device_combined_queryset, get_usage_data, convert_bytes)
from rest.customer.serializers import CustomerServerSerializer
from cloud.CloudService.tasks import get_all_vm
from integ.zabbix.zabbix_backend_models import ZabbixItems
from integ.zabbix.serializers import ZabbixItemsSerializer

KEY_MAP_DICT = {"receive": {"aggregate": {"key_": "net.if.in.sum"}, 
                                "average": {"key_": "net.if.in.avg"}},
                    "transmit": {"aggregate": {"key_": "net.if.out.sum"}, 
                                "average": {"key_": "net.if.out.avg"}},
                    "bandwidth": {"aggregate": {"key_": "net.if.bandwidth.sum"}, 
                                "average": {"key_": "net.if.bandwidth.avg"}},
                    "speed": {"aggregate": {"key_": "net.if.speed.sum"}, 
                                "average": {"key_": "net.if.speed.avg"}},
                    "inbound_error": {"aggregate": {"key_": "net.if.in.errors.sum"}, 
                                "average": {"key_": "net.if.in.errors.avg"}},
                    "outbound_error": {"aggregate": {"key_": "net.if.out.errors.sum"}, 
                                "average": {"key_": "net.if.out.errors.avg"}},
                    "inbound_discard": {"aggregate": {"key_": "net.if.in.discards.sum"}, 
                                "average": {"key_": "net.if.in.discards.avg"}},
                    "outbound_discard": {"aggregate": {"key_": "net.if.out.discards.sum"}, 
                                "average": {"key_": "net.if.out.discards.avg"}},
                    }


def get_assets_count(customer):
    device_mapping = {
        'switch': 'Switch',
        'firewall': 'Firewall',
        'load_balancer': 'Load Balancer',
        'storage_device': 'Storage Device',
        'bm_server': 'BMServer',
        'pdu': 'PDU',
        'mac_device': 'Mac Device',
        'cabinet' : 'Cabinet',
        'pod': 'Pod',
        'database': 'Database Server',
        'URL' : 'Other Devices',
        'Hypervisors': 'Hypervisors'
    }

    try:
        assets_count = {}

        assets_count['pod'] = {}
        assets_count['pod']['count'] = KubernetesPods.objects.filter(
            Q(account__cloud__customer=customer) |
            Q(account__aws_account__customer=customer) |
            Q(account__azure_account__customer=customer) |
            Q(account__gcp_account__customer=customer)
        ).count()

        assets_count['firewall'] = {}
        assets_count['firewall']['count'] = Firewall.objects.filter(customers=customer).count()

        assets_count['switch'] = {}
        assets_count['switch']['count'] = Switch.objects.filter(
            customers=customer,
            is_unitedconnect=False
        ).count()

        assets_count['load_balancer'] = {}
        assets_count['load_balancer']['count'] = LoadBalancer.objects.filter(
            customers=customer).count()

        assets_count['storage_device'] = {}
        assets_count['storage_device']['count'] = StorageDevice.objects.filter(
            customer=customer).count()

        assets_count['database'] = {}
        assets_count['database']['count'] = DatabaseServer.objects.filter(customer=customer).count()

        assets_count['mac_device'] = {}
        assets_count['mac_device']['count'] = MacDevice.objects.filter(
            customer=customer).count()

        assets_count['bm_server'] = {}
        assets_count['bm_server']['count'] = BMServer.objects.filter(server__customer=customer).count()

        assets_count['Hypervisors'] = {}
        assets_count['Hypervisors']['count'] = Server.objects.filter(customer=customer,instance__instance_type='Hypervisor').count()

        assets_count['cabinet'] = {}
        assets_count['cabinet']['count'] = Cabinet.objects.exclude(colocloud=None).filter(
            customers=customer,
            cabinet_type__cabinet_type__in=CABINET_VISIBLE_TO_CUSTOMER
        ).count()

        assets_count['PDU'] = {}
        colocloud_cabinets = Cabinet.objects.filter(colocloud__isnull=False).distinct()
        assets_count['PDU']['count'] = PDU.objects.exclude(cabinet=None).filter(
            cabinet__in=colocloud_cabinets,
            customer=customer,
            cabinet__cabinet_type__cabinet_type__in=CABINET_VISIBLE_TO_CUSTOMER
        ).count()

        private_cloud_list = PrivateCloud.objects.filter(customer__id=customer.id)

        assets_count['VM'] = {}
        assets_count['VM']['count'] = OpenStackVmMigration.objects.filter(cloud__in=private_cloud_list,
                                                                            is_visible=True).count()
        assets_count['VM']['count'] += VmwareVmMigration.objects.filter(cloud__in=private_cloud_list,
                                                                        is_visible=True).count()
        assets_count['VM']['count'] += VCloudVirtualMachines.objects.filter(cloud__in=private_cloud_list,
                                                                            is_visible=True).count()
        assets_count['VM']['count'] += ProxmoxVM.objects.filter(
            cluster__private_cloud__customer=customer,
            cluster__private_cloud__platform_type__in=['Proxmox', 'G3 KVM'], is_visible=True).count()
        assets_count['VM']['count'] += HypervVM.objects.filter(
            cluster__private_cloud__customer=customer, is_visible=True).count()
        assets_count['VM']['count'] += OCIResourceVM.objects.filter(account__customer=customer).count()
        # assets_count['VM']['count'] += len(list_all_azure_vms(request.user.id))
        assets_count['VM']['count'] += AwsVirtualMachine.objects.filter(account__customer=customer).count()
        # assets_count['VM']['count'] += len(list_all_vms.run(request.user.id))
        assets_count['VM']['count'] += AzureVM.objects.filter(account__customer=customer).count()
        assets_count['VM']['count'] += CustomVirtualMachine.objects.filter(
            private_cloud__in=private_cloud_list).count()
        assets_count['VM']['count'] += GCPInstance.objects.filter(account__customer=customer).count()
        assets_count['URL'] = {}
        assets_count['URL']['count'] = CustomDevice.objects.filter(
            customers=customer
        ).count()

        for key, value in assets_count.items():
            if key in device_mapping:
                assets_count[device_mapping[key]] = assets_count.pop(key)

        return assets_count
    except Exception as e:
        logger.error(e)
        return []

def get_cloud(customer):
    try:
        aws_accounts = AWSAccount.objects.filter(customer=customer,service_mesh=False)
        azure_accounts = AzureAccount.objects.filter(customer=customer)
        oci_accounts = OCIAccount.objects.filter(customer=customer)
        gcp_accounts = GCPAccount.objects.filter(customer=customer, service_mesh=False)

        aws_total_accounts = aws_accounts.count()
        aws_total_resources = sum(account.resources.all().count() for account in aws_accounts)

        azure_total_accounts = azure_accounts.count()
        azure_total_resources = sum(account.resources.all().count() for account in azure_accounts)

        oci_total_accounts = oci_accounts.count()
        oci_total_resources = sum(account.resources.all().count() for account in oci_accounts)

        gcp_total_accounts = gcp_accounts.count()
        gcp_total_resources = sum(account.resources.all().count() for account in gcp_accounts)

        return [
            {'name': 'AWS', 'accounts': aws_total_accounts, 'count': aws_total_resources},
            {'name': 'Azure', 'accounts': azure_total_accounts, 'count': azure_total_resources},
            {'name': 'OCI', 'accounts': oci_total_accounts, 'count': oci_total_resources},
            {'name': 'GCP', 'accounts': gcp_total_accounts, 'count': gcp_total_resources}
        ]
    except Exception as e:
        logger.error(e)
        return []

def get_status_count(name, data):
    handler = DeviceHandler(data)
    up, down, unknown, not_configured = handler.get_status_count()
    return {'count': len(data),
            'name': name,
            'active_count': up,
            'inactive_count': down,
            'unknown': unknown + not_configured}

def get_other_device_status_count(deviceList,name):
        up, down, unknown ,not_configured = 0,0,0,0
        for device in deviceList:
            if device.get_status()=="1":
                up+=1
            elif device.get_status()=="0":
                down+=1
            elif device.get_status()=='-1':
                unknown+=1
            else:
                not_configured+=1
        return {'count': len(deviceList),
                'name': name,
                'active_count': up,
                'inactive_count': down,
                'unknown': unknown + not_configured}

def get_assets_stat(customer):
    try:
        assets_stats = list()
        pods = KubernetesPods.objects.filter(
            Q(account__cloud__customer=customer) |
            Q(account__aws_account__customer=customer) |
            Q(account__azure_account__customer=customer) |
            Q(account__gcp_account__customer=customer)
        )
        assets_pod_dict = get_asset_stat("pod", pods)
        assets_stats.append(assets_pod_dict)

        private_cloud_list = PrivateCloud.objects.filter(customer__id=customer.id)
        openstack_vm = OpenStackVmMigration.objects.filter(cloud__in=private_cloud_list, is_visible=True)
        assets_openstack_vm_dict = get_asset_stat("VM", openstack_vm, 'last_known_state', 'SHUTOFF')

        vmware_vm = VmwareVmMigration.objects.filter(cloud__in=private_cloud_list, is_visible=True)
        assets_vmware_vm_dict = get_asset_stat("VM", vmware_vm, 'state', 'poweredOff')

        vcloud_vm = VCloudVirtualMachines.objects.filter(cloud__in=private_cloud_list, is_visible=True)
        assets_vcloud_vm_dict = get_asset_stat("VM", vcloud_vm, 'power_state', 'POWERED_OFF')

        proxmox_g3kvm_vm = ProxmoxVM.objects.filter(cluster__private_cloud__customer=customer.id,
                                                    cluster__private_cloud__platform_type__in=['Proxmox', 'G3 KVM'],
                                                    is_visible=True)
        assets_proxmox_g3kvm_vm_dict = get_asset_stat("VM", proxmox_g3kvm_vm, 'status', 'stopped')

        hyperv_vm = HypervVM.objects.filter(cluster__private_cloud__customer=customer.id, is_visible=True)
        assets_hyperv_vm_dict = get_asset_stat("VM", hyperv_vm, 'status', 'Off')

        assets_azure_vm_dict = dict()
        assets_aws_vm_dict = dict()
        try:
            azure_vm = AzureVM.objects.filter(account__customer=customer)
            assets_azure_vm_dict = get_asset_stat("VM", azure_vm, 'VM stopped')
        except Exception as e:
            logger.error('Not able to fetch Azure vms -> {}'.format(e.message))
        try:
            aws_vm = AwsVirtualMachine.objects.filter(account__customer=customer, account__service_mesh=False)
            assets_aws_vm_dict = get_asset_stat("VM", aws_vm, 'stopped')
        except Exception as e:
            logger.error('Not able to fetch AWS vms -> {}'.format(e.message))

        gcp_vm = GCPInstance.objects.filter(account__customer=customer)
        assets_gcp_vm_dict = get_asset_stat("VM", gcp_vm, 'status', 'TERMINATED')

        oracle_vm = OCIResourceVM.objects.filter(account__customer=customer)
        assets_oracle_vm_dict = get_asset_stat("VM", oracle_vm, 'STOPPED')

        custom_vms = CustomVirtualMachine.objects.filter(private_cloud__in=private_cloud_list)
        assets_custom_vm_dict = get_status_count("custom_vm", custom_vms)

        assets_vm_dict = {
            "name": "VM", "count": (
                        assets_openstack_vm_dict['count'] + assets_vmware_vm_dict['count'] + assets_vcloud_vm_dict[
                    'count']
                        + assets_proxmox_g3kvm_vm_dict['count'] + assets_hyperv_vm_dict['count'] +
                        assets_custom_vm_dict['count']),
            "active_count": (assets_openstack_vm_dict['active_count'] + assets_vmware_vm_dict['active_count'] +
                                assets_vcloud_vm_dict[
                                    'active_count'] + assets_proxmox_g3kvm_vm_dict['active_count'] +
                                assets_hyperv_vm_dict['active_count'] + assets_custom_vm_dict['active_count']),
            "inactive_count": (assets_openstack_vm_dict['inactive_count']
                                + assets_vmware_vm_dict['inactive_count']
                                + assets_vcloud_vm_dict['inactive_count']
                                + assets_proxmox_g3kvm_vm_dict['inactive_count']
                                + assets_hyperv_vm_dict['inactive_count']
                                + assets_custom_vm_dict['inactive_count']),
            'unknown': assets_custom_vm_dict['unknown']
        }
        if assets_aws_vm_dict:
            assets_vm_dict['count'] += assets_aws_vm_dict['count']
            assets_vm_dict['active_count'] += assets_aws_vm_dict['active_count']
            assets_vm_dict['inactive_count'] += assets_aws_vm_dict['inactive_count']

        if assets_azure_vm_dict:
            assets_vm_dict['count'] += assets_azure_vm_dict['count']
            assets_vm_dict['active_count'] += assets_azure_vm_dict['active_count']
            assets_vm_dict['inactive_count'] += assets_azure_vm_dict['inactive_count']

        if assets_gcp_vm_dict:
            assets_vm_dict['count'] += assets_gcp_vm_dict['count']
            assets_vm_dict['active_count'] += assets_gcp_vm_dict['active_count']
            assets_vm_dict['inactive_count'] += assets_gcp_vm_dict['inactive_count']

        if assets_oracle_vm_dict:
            assets_vm_dict['count'] += assets_oracle_vm_dict['count']
            assets_vm_dict['active_count'] += assets_oracle_vm_dict['active_count']
            assets_vm_dict['inactive_count'] += assets_oracle_vm_dict['inactive_count']

        assets_stats.append(assets_vm_dict)
        # Cabinets stats count
        cabinets = Cabinet.objects.exclude(colocloud=None).filter(
            customers=customer,
            cabinet_type__cabinet_type__in=CABINET_VISIBLE_TO_CUSTOMER
        )
        assets_cab_dict = get_asset_stat("cabinet", cabinets, 'is_allocated', False)
        assets_stats.append(assets_cab_dict)
        # Firewalls Stats count
        firewalls = Firewall.objects.filter(customers=customer)
        assets_firewall_dict = get_status_count("firewall", firewalls)
        assets_stats.append(assets_firewall_dict)
        # Switches Stats count
        switches = Switch.objects.filter(
            customers=customer,
            is_unitedconnect=False
        )
        assets_switch_dict = get_status_count("switch", switches)
        assets_stats.append(assets_switch_dict)
        # LoadBalancer Stats count
        loadbalancers = LoadBalancer.objects.filter(
            customers=customer)
        assets_lb_dict = get_status_count("load_balancer", loadbalancers)
        assets_stats.append(assets_lb_dict)
        # Storage Device Stats count
        storage_devices = StorageDevice.objects.filter(
            customer=customer)
        assets_sd_dict = get_status_count("storage_device", storage_devices)
        assets_stats.append(assets_sd_dict)
        # Mac Devices stats count
        mac_devices = MacDevice.objects.filter(customer=customer)
        assets_mac_dict = get_status_count("mac_device", mac_devices)
        assets_stats.append(assets_mac_dict)
        # BM Server stats count
        bms = BMServer.objects.filter(
            server__customer=customer)
        assets_bmserver_dict = get_status_count("bm_server", bms)
        assets_stats.append(assets_bmserver_dict)
        # PDU stats count
        colocloud_cabinets = Cabinet.objects.filter(colocloud__isnull=False).distinct()
        pdus = PDU.objects.exclude(cabinet=None).filter(
            cabinet__in=colocloud_cabinets,
            customer=customer,
            cabinet__cabinet_type__cabinet_type__in=CABINET_VISIBLE_TO_CUSTOMER
        )
        assets_pdu_dict = get_status_count("PDU", pdus)
        assets_stats.append(assets_pdu_dict)

        # Otherdevice stats count
        otherdevice = CustomDevice.objects.filter(
            customers=customer
        )
        asset_other_dict = get_other_device_status_count(otherdevice,"URL")
        assets_stats.append(asset_other_dict)
        #Hypervisor stats count
        hypervisors = Server.objects.filter(customer=customer, instance__instance_type='Hypervisor')
        up = 0
        down = 0
        unknown = 0
        for hypervisor in hypervisors:
            serializer = CustomerServerSerializer()
            serialized_data = serializer.get_status(hypervisor)
            serialized_data_conv = str(serialized_data)
            if serialized_data_conv == "1":
                up += 1
            elif serialized_data_conv == "0":
                down += 1
            else:
                unknown += 1

        assets_hypervisor_dict = {
            "count": hypervisors.count(),
            "name": "hypervisor",
            "active_count": up,
            "inactive_count": down,
            "unknown": unknown
        }
        assets_stats.append(assets_hypervisor_dict)
        
        return assets_stats
    except Exception as error:
        logger.error(error)
        return []


def get_datacenter(customer):
    cloud_data = []
    try:
        colo_clouds = ColoCloud.objects.filter(customer=customer)

        for cloud in colo_clouds:
            total_device_count_cloud = 0
            virtual_machine_count = 0
            host_count = 0
            cabinet_count = 0
            pdu_count = 0

            cabinets = cloud.cabinets.filter(
                customers=customer,
                cabinet_type__cabinet_type__in=CABINET_VISIBLE_TO_CUSTOMER
            )

            pdus = PDU.objects.filter(
                cabinet__in=cabinets, customer=customer
            )

            cabinet_count = cabinets.count()
            pdu_count = pdus.count()

            private_clouds = PrivateCloud.objects.filter(colocation_cloud=cloud, customer=customer)

            for private_cloud in private_clouds:
                if str(private_cloud.platform_type) == 'Nutanix':
                    # Assuming there is only one Prism per PrivateCloud
                    prism = private_cloud.prisms.first()
                    if prism and 'cluster' in prism.components_to_discover:
                        clusters = prism.clusters.all()
                        for cluster in clusters:
                            health = cluster.health_summary
                            virtual_machine_count += health.get('virtual_machine', {}).get('total', 0)
                            host_count += health.get('host', {}).get('total', 0)
                else:
                    total_device_count_cloud += private_cloud.device_count + private_cloud.vms_count


            cloud_data.append({
                'name': cloud.name,
                'total_device_count': total_device_count_cloud,
                'virtual_machine_count': virtual_machine_count,
                'host_count': host_count,
                'cabinet_count': cabinet_count,
                'pdu_count': pdu_count
            })
        return cloud_data

    except Exception as e:
        logger.error(e)
        return []
 
def tag_device(customer):
    try:
        tag_counts = {}
        all_tags = Tag.objects.filter(customer=customer)
        all_models = [
            'switch_tags', 'firewall_tags', 'loadbalancer_tags','storagedevice_tags', 'server_tags', 'pdu_tags', 'macdevice_tags', 
            'mobiledevice_tags', 'databaseserver_tags', 'customdevice_tags', 'cabinet_tags'
        ]
        if all_tags is not None:
            for tag in all_tags:
                tag_count = 0
                for model_name in all_models:
                    related_model_queryset = getattr(tag, model_name).all()
                    tag_count += related_model_queryset.count()
                if tag_count > 0:
                    tag_counts[tag.tag_name] = tag_count

        return tag_counts
    except Exception as e:
        logger.error(e)
        return []

import re


def device_by_os_type_data(customer, user_id):
    try:
        os_device_count = defaultdict(int)
        os_models = ['servers', 'bmserver_set', 'mac_devices', 'storage_devices']
        all_os_dis = OperatingSystem.objects.values_list('name', flat=True).distinct()
        all_os = [OperatingSystem.objects.filter(name=os).first() for os in all_os_dis]
        os_name_to_platform_type = {os.name.lower(): os.platform_type for os in all_os}
        for os in all_os:
            for model_name in os_models:
                if hasattr(os, model_name):
                    if model_name == 'bmserver_set':
                        related_queryset = getattr(os, model_name).filter(server__customer=customer.id)
                    elif model_name == 'servers':
                        related_queryset = getattr(os, model_name).filter(customer=customer.id, instance__instance_type='Hypervisor')
                    else:
                        related_queryset = getattr(os, model_name).filter(customer=customer.id)
                    device_count = related_queryset.count()
                    if device_count > 0:
                        os_device_count[os.platform_type] += device_count
                else:
                    logger.warning("Model name '{}' not found in OperatingSystem instance.".format(model_name))

        # Get counts for all VMs
        data = get_all_vm(user_id.id, customer.id)
        devices = data.get('data', [])
        ssr_os_count = defaultdict(int)
        for device in devices:
            ssr_os = device.get('ssr_os')
            os = device.get('os')
            if ssr_os and ssr_os != "N/A":
                key = ssr_os
            elif os != "N/A":
                match = re.match(r'^[\w-]+', os)
                if match:
                    first_segment = match.group(0).lower()
                else:
                    first_segment = os.lower()
                key = os_name_to_platform_type.get(first_segment, os)
            else:
                key = os 

            if key != "N/A":
                ssr_os_count[key] += 1

        combined_device_count = defaultdict(int, os_device_count)
        for os_type, count in ssr_os_count.items():
            combined_device_count[os_type] += count

        return dict(combined_device_count)

    except Exception as e:
        logger.error("An error occurred while fetching device data: {}".format(e))
        return {}

def device_by_os_version_data(customer, user_id):
    try:
        os_device_count = {}
        os_models = ['servers', 'bmserver_set', 'mac_devices', 'storage_devices']
        all_os_dis = OperatingSystem.objects.values_list('name', flat=True).distinct()
        all_os = [OperatingSystem.objects.filter(name=os).first() for os in all_os_dis]
        for os in all_os:
            device_count = 0
            for model_name in os_models:
                if hasattr(os, model_name):
                    if model_name == 'bmserver_set':
                        related_model_queryset = getattr(os, model_name).filter(server__customer=customer.id)
                    elif model_name == 'servers':
                        related_model_queryset = getattr(os, model_name).filter(customer=customer.id, instance__instance_type='Hypervisor')
                    else:
                        related_model_queryset = getattr(os, model_name).filter(customer=customer.id)
                    
                    device_count += related_model_queryset.count()
            
            if device_count > 0:
                key = "{}-----{}".format(os.name, os.version)
                os_device_count[key] = device_count

        # Get counts for all VMs
        data = get_all_vm(user_id.id, customer.id)
        devices = data.get('data', [])
        os_count = {}

        for device in devices:
            os_version = device.get('os')
            if os_version != "N/A":
                if os_version in os_count:
                    os_count[os_version] += 1
                else:
                    os_count[os_version] = 1

        combined_device_count = defaultdict(int, os_device_count)

        for os_type, count in os_count.items():
            if os_type:
                combined_device_count[os_type] += count

        return dict(combined_device_count)
        
    except Exception as e:
        logger.error("Error occurred: {}".format(e))
        return []

def aws_resource_count_by_type(customer):
    try:
        get_queryset = AWSAccount.objects.filter(customer=customer)
        resource_types = AwsResourceType.objects.\
                                filter(awsresource__account__in = get_queryset).\
                                        with_resource_count().order_by('name')
        serializer = AwsResourceTypeWithCountSerializer(resource_types,many=True)
        return serializer.data
    except Exception as e:
        logger.error(e)
        return []

def oci_resource_count_by_type(customer):
    try:
        filter_criteria = {
            'customer': customer
        }
        get_queryset = OCIAccount.objects.managed().filter(**filter_criteria)
        resource_types = OCIResourceType.objects.filter(
                ociresource__account__in=get_queryset
            ).with_resource_count()
        serializer = OCIResourceTypeWithCountSerializer(resource_types, many=True)
        return serializer.data
    except Exception as e:
        logger.error(e)
        return []

def gcp_resource_count_by_type(customer):
    try:
        filter_criteria = {
            'customer': customer
        }
        get_queryset = GCPAccount.objects.managed().filter(**filter_criteria)
        resource_types = GCPResourceType.objects.filter(
                gcpresource__account__in=get_queryset
            ).with_resource_count()
        serializer = GCPResourceTypeWithCountSerializer(resource_types, many=True)
        return serializer.data
    except Exception as e:
        logger.error(e)
        return []

def azure_resource_count_by_type(customer):
    try:
        get_queryset = AzureAccount.objects.filter(customer=customer)
        resource_types = AzureResourceType.objects.\
                        filter(azureresource__account__in=get_queryset).\
                        with_resource_count().order_by('name')
        serializer = AzureResourceTypeWithCountSerializer(resource_types, many=True)
        return serializer.data
    except Exception as e:
        logger.error(e)
        return []
        
def azure_region(customer):
    try:
        location_list = AzureGlobalLocations.objects.all()
        results = []
        total_resource_count = 0

        for location in location_list:
            queryset = AzureResource.objects.managed().filter(account__customer=customer, region=location.short_name)
            serializer_class = ManagedAzureResourceListSerializer
            serializer = serializer_class(queryset, many=True)
            serialized_data = serializer.data
            if len(serialized_data)>0:
                total_resource_count += len(serialized_data)
                results.append({
                    'count': len(serialized_data),
                    'name': location.short_name
                    })
        return results
    except Exception as e:
        logger.error(e)
        return []

def aws_region(customer):
    try:
        location_list = REGIONS
        results = []
        total_resource_count = 0

        for region in location_list:
            location = region["key"]
            values = region["value"]
            queryset = AwsResource.objects.managed().filter(account__customer=customer, region=values)
            serializer_class = ManagedAwsResourceListSerializer
            serializer = serializer_class(queryset, many=True)
            serialized_data = serializer.data
            if len(serialized_data) > 0:
                total_resource_count += len(serialized_data)
                results.append({
                    'count': len(serialized_data),
                    'name': location
                })

        return results
    except Exception as e:
        logger.error(e)
        return []

def oci_region(customer):
    try:
        location_list = Region
        results = []
        total_resource_count = 0

        for region in location_list:
            location = region["display"]
            values = region["value"]
            queryset = OCIResource.objects.managed().filter(account__customer=customer, region=values)
            serializer_class = OCIResourceListSerializer
            serializer = serializer_class(queryset, many=True)
            serialized_data = serializer.data
            if len(serialized_data) > 0:
                total_resource_count += len(serialized_data)
                results.append({
                    'count': len(serialized_data),
                    'name': location
                })

        return results
    except Exception as e:
        logger.error(e)
        return []

def gcp_region(customer):
    try:
        results = []
        total_resource_count = 0
        regions = GCPResource.objects.filter(account__customer=customer).values_list('region', flat=True).distinct()

        for region in regions:
            queryset = GCPResource.objects.managed().filter(account__customer=customer, region=region)
            serializer_class = GCPManagedResourceListSerializer
            serializer = serializer_class(queryset, many=True)
            serialized_data = serializer.data
            
            if len(serialized_data) > 0:
                total_resource_count += len(serialized_data)
                results.append({
                    'count': len(serialized_data),
                    'name': region
                })

        return results
    except Exception as e:
        logger.error("Error in gcp_region function: {}".format(str(e)))
        return []  

def private_region(customer,platform):
    try:
        cloud_instances = PrivateCloud.objects.filter(customer=customer, platform_type=platform)
        result = []
        location_counts = defaultdict()

        for cloud_data in cloud_instances:
            location = cloud_data.colocation_cloud.location
            if location:
                # location_counts[location] = location_counts.get(location, 0) + 1
                location_counts[location] = 1
                data = {
                    'count': location_counts[location],
                    'name': location
                }
                result.append(data)
        return result
    except Exception as e:
        logger.error(e)
        return []

def private_tags(customer, private_cloud_names):
    count_data = defaultdict(int)
    try:
        for platform_types in private_cloud_names:
            cloud_instances = PrivateCloud.objects.filter(customer=customer, platform_type=platform_types)
            related_models = [
                'switch', 'load_balancer', 'customdevice', 'firewall', 
                'storage_device', 'mac_device', 'servers', 'bm_server'
            ]

            for cloud_instance in cloud_instances:
                for model_name in related_models:
                    related_objects = getattr(cloud_instance, model_name).all()
                    for obj in related_objects:
                        tags = obj.server.tags.all() if model_name == "bm_server" else obj.tags.all()

                        for tag in tags:
                            count_data[tag.tag_name] += 1
        return count_data
    except Exception as e:
        logger.error(e)
        return []
        

def get_current_cloud_cost(self, customer):
    try:
        data = []        
        # Azure
        from cloud.AzureAdapter.views import calculate_total_cost
        azure_accounts = AzureAccount.objects.filter(customer=customer)
        azure_result = calculate_total_cost(azure_accounts)
        azure_data = OrderedDict([
            ('name', "Azure"),
            ('count', azure_result.get("current_cost").get("amount"))
        ])
        data.append(dict(azure_data))
        # Aws
        account_list = AWSAccount.objects.filter(customer=customer)
        total_cost = 0

        for account in account_list:
            cost = account.get_current_month_cost()
            if cost is not None:
                total_cost += int(cost.get('amount', 0))
        azure_data = {
            'name': "AWS",
            'count': total_cost,   
        }
        data.append(dict(azure_data))
        # Oracle
        account_list = OCIAccount.objects.filter(customer=customer)
        total_cost = 0

        for account in account_list:
            oci_cost = ManagedOCIAccountListSerializer()
            cost = oci_cost.get_current_month_cost(account)
            if cost is not None:
                total_cost += int(cost.get('amount', 0))
        azure_data = {
            'name': "OCI",
            'count': total_cost,   
        }
        data.append(dict(azure_data))
        # GCP
        account_list = GCPAccount.objects.filter(customer=customer, service_mesh=False)
        total_cost = 0
        for account in account_list:
            cost = account.get_current_month_cost()
            if cost is not None:
                total_cost += int(cost.get('amount', 0))

        google_cloud_data = OrderedDict([
            ('name',"Gcp"),
            ('count', total_cost)
        ])
        data.append(dict(google_cloud_data))

        return data
    except Exception as e:
        logger.error(e)
        return []


def get_base_queryset(customer):
    return InboundDedupAlerts.objects.filter(customer=customer).get_only_open_and_recently_resolved()


def count_alert(count_by, customer):
    try:
        attribute_map = {
            'device_type': 'device_type',
            'alert_source': 'source__name',
            'severity': 'severity',
        }

        base_query = get_base_queryset(customer)

        result = []
        if count_by == 'cloud_type':
            count_by = 'private_cloud'
        if count_by in ['device_type', 'alert_source', 'severity']:
            field = attribute_map.get(count_by)
            query = base_query.values(field).annotate(event_count=Count('id')).order_by('-event_count')

            for item in query:
                if count_by == 'severity':
                    result.append({
                        'severity': EventSeverity.get_name_by_value(item['severity']),
                        'count': item['event_count']
                    })
                else:
                    value = item[field] if item[field] else 'Other'
                    result.append({count_by: value, 'count': item['event_count']})

        elif count_by in ['datacenter', 'private_cloud']:
            query = (
                base_query.values('content_type', 'device_id')
                .annotate(event_count=Count('id'))
                .order_by('-event_count')[:]
            )
            result_dict = {}
            for item in query:
                try:
                    content_type_id = item['content_type']
                    ct = ContentType.objects.get(id=content_type_id)
                    device = ct.get_object_for_this_type(pk=item['device_id'])
                    related_name = getattr(device, count_by, None)
                    related_name = related_name.name if related_name else 'Other'
                except (ObjectDoesNotExist, Exception) as e:
                    related_name = 'Other'
                    if isinstance(e, Exception):
                        print("Unexpected error for {}: {}".format(count_by, e))
                if related_name in result_dict:
                    result_dict[related_name] += item['event_count']
                else:
                    result_dict[related_name] = item['event_count']
            result = [{'datacenter' if count_by == 'datacenter' else 'private_cloud': key, 'count': value}
                      for key, value in result_dict.items()]

        elif count_by.lower() == 'status':
            result = []
            status_query = base_query.get_only_open_and_recently_resolved().get_count_by_status()
            status_mapping = {0: "Open", 1: "Resolved"}
            result = list(map(lambda item: {"count": item[1], "name": status_mapping.get(item[0], "unknown")}, status_query.items()))


        return result
    except Exception as e:
        logger.error(e)
        return []

def gcp_account_total_cost(customer):
    try:
        total_cost = 0
        result = []
        account_list = GCPAccount.objects.filter(customer=customer, service_mesh=False, cost_analysis = True)
        for account in account_list:
            cost = account.get_current_month_cost()
            if cost is not None:
                total_cost = int(cost.get('amount', 0))
            result.append({'count': total_cost, 'name':account.name})
        return result
    except Exception as e:
        logger.error(e)
        return []


def azure_account_total_cost(customer):
    try:
        total_cost = 0
        result = []
        account_list = AzureAccount.objects.filter(customer=customer, cost_analysis = True)
        for account in account_list:
            cost = account.get_current_month_cost()
            if cost is not None:
                total_cost = int(cost.get('amount', 0))
            result.append({'count': total_cost, 'name':account.name})
        return result
    except Exception as e:
        logger.error(e)
        return []

def aws_account_total_cost(customer):
    try:
        total_cost = 0
        result = []
        account_list = AWSAccount.objects.filter(customer=customer, cost_analysis = True)
        for account in account_list:
            cost = account.get_current_month_cost()
            if cost is not None:
                total_cost = int(cost.get('amount', 0))
                result.append({'count': total_cost, 'name':account.name})
        return result
    except Exception as e:
        logger.error(e)
        return []

def oci_account_total_cost(customer):
    try:
        total_cost = 0
        result = []
        account_list = OCIAccount.objects.filter(customer=customer, cost_analysis = True)
        for account in account_list:
            a = ManagedOCIAccountListSerializer()
            cost = a.get_current_month_cost(account)
            if cost is not None:
                total_cost = int(cost.get('amount', 0))
                result.append({'count': total_cost, 'name':account.name})
        return result
    except Exception as e:
        logger.error(e)
        return []

def cost_by_region(customer):
    try:
        account_models = [AWSAccount, AzureAccount, OCIAccount, GCPAccount]
        datas = []
        data = None

        for AccountModel in account_models:
            accounts = AccountModel.objects.filter(customer=customer)

            for account in accounts:
                if AccountModel in [OCIAccount, GCPAccount]:
                    if getattr(account.cache_data, 'all', None):
                        for region_data in account.cache_data.all():
                            data = region_data.cost_by_region
                else:
                    if getattr(account, 'cache_data', None):
                        data = account.cache_data.cost_by_region
                filtered_data = []
                if data is not None:
                    for sublist in data:
                        if isinstance(sublist, dict) and "is_current" in sublist and sublist["is_current"]:
                            filtered_data.append(sublist.get("data"))

                if filtered_data:
                    datas.append(filtered_data)
        return datas

    except Exception as e:
        print("===================",e,"==============")
        print("An error occurred while processing customer {}: {}".format(customer, str(e)))
        return []


def cost_by_service(customer):
    try:
        account_models = [AWSAccount, AzureAccount, OCIAccount, GCPAccount]
        datas = []
        for AccountModel in account_models:
            accounts = AccountModel.objects.filter(customer=customer)
            for account in accounts:
                data = None
                if AccountModel in [OCIAccount, GCPAccount]:
                    if getattr(account.cache_data, 'all', None):
                        for region_data in account.cache_data.all():
                            data = region_data.cost_by_service
                else:
                    if getattr(account, 'cache_data', None):
                        data = account.cache_data.cost_by_service
                filtered_data = []
                if data is not None:
                    for sublist in data:
                        if isinstance(sublist, dict) and "is_current" in sublist and sublist["is_current"]:
                            filtered_data.append(sublist.get("data"))

                if filtered_data:
                    datas.append(filtered_data)
        return datas
    except Exception as e:
        logger.error(e)
        return []

def azure_tag(customer):
    try:
        accounts = AzureResource.objects.filter(account__customer=customer)
        tag_count = {}
        for account in accounts:
            tags = account.tags 
            if tags:
                for tag,values in tags.items():
                    tag_name = tag 
                    if tag_name:
                        tag_count[values] = tag_count.get(values, 0) + 1
        
        return tag_count
    except Exception as e:
        logger.error(e)
        return []

def oci_tag(customer):
    try:
        accounts = OCIResourceVM.objects.filter(account__customer=customer)
        tag_count = {}
        for account in accounts:
            tags = account.tags 
            if tags:
                for tag,values in tags.items():
                    tag_name = tag 
                    if tag_name:
                        tag_count[values] = tag_count.get(values, 0) + 1

        return tag_count
    except Exception as e:
        logger.error(e)
        return []

def gcp_tag(customer):
    try:
        accounts = GCPInstance.objects.filter(account__customer=customer)
        tag_count = {}
        
        for account in accounts:
            tags = account.tags.all()
            for tag in tags:
                tag_name = tag.tag_name
                if tag_name:
                    tag_count[tag_name] = tag_count.get(tag_name, 0) + 1 
        return tag_count
    except Exception as e:
        logger.error(e)
        return []

def metrice_data_latest(customer, device_list=None, cpu_flag=False, memory_flag=False, storage_flag=False, top_count=None):
    try:
        if device_list:
            cpu_memeory_utilization_data = get_metric_cpu_memory_utilization_data(
                customer, None, device_list, cpu_flag, memory_flag, storage_flag, top_count)
            return cpu_memeory_utilization_data if cpu_memeory_utilization_data else []
        else:
            colocloud_objects = ColoCloud.objects.filter(customer=customer)
            datacenter_uuids = [colocloud.uuid for colocloud in colocloud_objects]
            if datacenter_uuids:
                customer = customer
                cpu_memeory_utilization_data = get_metric_cpu_memory_utilization_data(
                    customer, datacenter_uuids, None, cpu_flag, memory_flag, storage_flag, top_count)
                return cpu_memeory_utilization_data if cpu_memeory_utilization_data else []
    except Exception as e:
        logger.error(e)
        return []


def metrice_data_period(customer, device_list=None, cpu_flag=False, memory_flag=False, 
                        storage_flag=False, from_time=None, to_time=None, top_count=None):
    try:
        if device_list:
            cpu_memeory_utilization_data = get_metric_cpu_memory_utilization_data_period(
                customer, None, device_list, cpu_flag, memory_flag, storage_flag, from_time, to_time)
        else:
            colocloud_objects = ColoCloud.objects.filter(customer=customer)
            datacenter_uuids = [colocloud.uuid for colocloud in colocloud_objects]
            if datacenter_uuids:
                cpu_memeory_utilization_data = get_metric_cpu_memory_utilization_data_period(
                    customer, datacenter_uuids, None, cpu_flag, memory_flag, storage_flag, from_time, to_time, top_count)
        return cpu_memeory_utilization_data if cpu_memeory_utilization_data else []
    except Exception as e:
        logger.error(e)
        raise Exception(e)
        return []


def metrice_network(customer, device_list=None):
    try:
        colocloud_objects = ColoCloud.objects.filter(customer=customer)
        datacenter_uuids = [colocloud.uuid for colocloud in colocloud_objects]    
        combined_queryset = get_device_combined_queryset(customer, device_list=device_list, datacenter_uuids=datacenter_uuids)
        interfaces_data = []
        zabbix = customer.zabbixcustomer.api.zabbix
        for device in combined_queryset:
            if device.zabbix:
                host_id = device.zabbix.host_id
                result = zabbix.item.get(
                    output=["itemid", "name", "key_", "lastvalue", "units"],
                    hostids=host_id,
                    search={"key_": "net.if"}
                )

                interface_names = []
                for item in result:
                    key = item.get('key_')
                    if 'net.if.name' in key[:15]:
                        value = item.get('lastvalue')
                        interface_names.append(value)
                get_data = get_interface_items(result, interface_names)
                for data in get_data:
                    if 'itemid' in data.keys():
                        interfaces_data.append(OrderedDict([
                            ('host', OrderedDict([
                                ('name', device.name),
                                ('host_id', host_id),
                                ('device_uuid', device.uuid),
                                ('device_type', device.DEVICE_TYPE)
                            ])),
                            ('interface_name', data['name']),
                            ('interface_itemid', data['itemid']),
                            ('interface_status', data['status']),
                            ('receive', OrderedDict([
                                ('name', data['receive_name']),
                                ('value', data['receive']),
                                ('item_id', data['receive_itemid']),
                                ('converted_value', convert_bytes(float(data['receive'])))
                            ])),
                            ('transmit', OrderedDict([
                                ('name', data['transmit_name']),
                                ('value', data['transmit']),
                                ('item_id', data['transmit_itemid']),
                                ('converted_value', convert_bytes(float(data['transmit'])))
                            ])),
                            ('bandwidth', OrderedDict([
                                ('name', data['bandwidth_name']),
                                ('value', data['bandwidth']),
                                ('item_id', data['bandwidth_itemid']),
                                ('converted_value', round(float(data['bandwidth']), 3)),
                                ('units', data['units'])
                            ])),
                            ('speed', OrderedDict([
                                ('name', data['speed_name']),
                                ('value', data['speed']),
                                ('item_id', data['speed_itemid']),
                                ('converted_value', convert_bytes(float(data['speed'])))
                            ])),
                            ('inbound_discard', OrderedDict([
                                ('name', data['inbound_discards_name']),
                                ('value', data['inbound_discards']),
                                ('item_id', data['inbound_discards_itemid'])
                            ])),
                            ('inbound_error', OrderedDict([
                                ('name', data['inbound_errors_name']),
                                ('value', data['inbound_errors']),
                                ('item_id', data['inbound_errors_itemid'])
                            ])),
                            ('outbound_discard', OrderedDict([
                                ('name', data['outbound_discards_name']),
                                ('value', data['outbound_discards']),
                                ('item_id', data['outbound_discards_itemid'])
                            ])),
                            ('outbound_error', OrderedDict([
                                ('name', data['outbound_errors_name']),
                                ('value', data['outbound_errors']),
                                ('item_id', data['outbound_errors_itemid'])
                            ]))
                        ]))
        return interfaces_data if interfaces_data else []
    except Exception as e:
        logger.error(e)
        return []


def metrice_network_by_group(customer, view, network_metric, device_list=None, top_count=10):
    if device_list:
        datacenter_uuids = None
    else:
        colocloud_objects = ColoCloud.objects.filter(customer=customer)
        datacenter_uuids = [colocloud.uuid for colocloud in colocloud_objects]
    combined_queryset = get_device_combined_queryset(customer, device_list=device_list, datacenter_uuids=datacenter_uuids)
    zabbix = customer.zabbixcustomer.api.zabbix
    host_ids = []
    result_network = []
    host_device_map = {}
    for device in combined_queryset:
        if device.zabbix:
            host_id = device.zabbix.host_id
            host_ids.append(host_id)
            host_device_map[host_id] = device.name
    if len(host_ids):
        latest_data = zabbix.item.get(
            output=["itemid", "name", "lastvalue", "hostid"],
            hostids=host_ids,
            search=KEY_MAP_DICT[network_metric][view]
        )
        data = [item for item in latest_data if float(item.get("lastvalue", 0)) != 0]
        usage_data = sorted(data, key=lambda x: float(x["lastvalue"]), reverse=True)
        if top_count:
            usage_data = usage_data[:top_count]
        for item in usage_data:
            result_network.append(OrderedDict([
                ("name", host_device_map[int(item.get("hostid"))]),
                ('value', convert_bytes(float(item.get('lastvalue'))) if network_metric in ["receive", "transmit", "speed"] 
                 else round(float(item.get('lastvalue')), 3))
            ]))
        return result_network if result_network else []
    else:
        return []


def metrice_network_by_group_period(customer, view, network_metric, device_list=None, 
                                    from_time=None, to_time=None, top_count=None):
    print ("view data---------------", view, network_metric)
    if device_list:
        datacenter_uuids = None
    else:
        colocloud_objects = ColoCloud.objects.filter(customer=customer)
        datacenter_uuids = [colocloud.uuid for colocloud in colocloud_objects]
    combined_queryset = get_device_combined_queryset(customer, device_list=device_list, datacenter_uuids=datacenter_uuids)
    zabbix = customer.zabbixcustomer.api.zabbix
    host_ids = []
    host_device_map = {}
    interface_result = []
    print ("length of comnied yahgdsadas-----------", len(combined_queryset))
    for device in combined_queryset:
        if device.zabbix:
            host_id = device.zabbix.host_id
            host_ids.append(host_id)
            host_device_map[host_id] = device.name
    print ("hostids----------------", host_ids)
    if len(host_ids):
        print ("key map dict-----------", KEY_MAP_DICT[network_metric][view])
        item_ids = zabbix.item.get(
            output=["itemid", "name", "key_", "lastvalue", "hostid"],
            hostids=host_ids,
            search=KEY_MAP_DICT[network_metric][view]
        )
        print ("lasteted value data------", item_ids)
        result = item_ids
        if top_count:
            data = [item for item in item_ids if item.get("lastvalue", 0) != 0]
            result = sorted(data, key=lambda x: x["lastvalue"], reverse=True)[:top_count]
        print ("result---------------------", result)
        for item in result:
            interfaces_data = zabbix.history.get(
                itemids=item['itemid'], hostids=int(item['hostid']), sortfield='clock', 
                history="0", time_from=from_time, time_till=to_time)
            print ("interfaces data-------------", interfaces_data)
            if interfaces_data:
                interfaces_data.sort(key=lambda x: x['clock'])
            if network_metric in ["transmit", "receive", "speed"]:
                interface_result.append(OrderedDict([
                    ("name", host_device_map[int(item['hostid'])]),
                    ("data", [{'clock': item['clock'], 'value': round(convert_to_megabytes(float(item['value'])), 3)} 
                                for item in interfaces_data]),
                ]))
            else:
                interface_result.append(OrderedDict([
                    ("name", host_device_map[int(item['hostid'])]),
                    ("data", [{'clock': item['clock'], 'value': round(float(item['value']), 3)} 
                                for item in interfaces_data]),
                ]))
        return interface_result if interface_result else []
    else:
        return []


def metrice_network_period(customer, metrics_network_data, device_list=None,
                           from_time=None, to_time=None, top_count=None):
    try:
        if device_list:
            datacenter_uuids = None
        else:
            colocloud_objects = ColoCloud.objects.filter(customer=customer)
            datacenter_uuids = [colocloud.uuid for colocloud in colocloud_objects]
        combined_queryset = get_device_combined_queryset(customer, device_list=device_list, datacenter_uuids=datacenter_uuids)
        zabbix = customer.zabbixcustomer.api.zabbix
        interfaces_data = []
        host_ids = []
        host_device_map = {}
        KEY_METRIC_DICT = {
            'speed': "net.if.speed[ifSpeed.",
            "bandwidth": "net.if.bandwidth[ifBandwidth.",
            "transmit": "net.if.out[ifOutOctets.",
            "receive": "net.if.in[ifInOctets.",
            "inbound_error": "net.if.in.errors[ifInErrors.",
            "outbound_error": "net.if.out.errors[ifOutErrors.",
            "inbound_discard": "net.if.in.discards[ifInDiscards.",
            "outbound_discard": "net.if.out.discards[ifOutDiscards."
        }
        for device in combined_queryset:
            if device.zabbix:
                host_id = device.zabbix.host_id
                host_ids.append(host_id)
                host_device_map[host_id] = device.name
        result = zabbix.item.get(
            output=["itemid", "name", "key_", "lastvalue", "hostid"],
            hostids=host_ids,
            search={"key_": KEY_METRIC_DICT[metrics_network_data]}
        )
        if result:
            sorted_result = result
            if top_count:
                data = [item for item in result if float(item.get("lastvalue", 0)) != 0]
                sorted_result = sorted(data, key=lambda x: float(x["lastvalue"]), reverse=True)[:top_count]
            for item in sorted_result:
                itemid = int(item.get('itemid'))
                history_data = zabbix.history.get(
                    itemids=[itemid],
                    history="0",
                    time_from=from_time,
                    time_till=to_time
                )
                interfaces_history_data = []
                for data in history_data:
                    interfaces_history_data.append(OrderedDict([
                                ('value', round(convert_to_megabytes(float(data.get('value'))), 3) if metrics_network_data in 
                                 ["speed", "receive", "transmit"] else round(float(data.get('value')), 3)),
                                ('clock', data.get('clock')),
                            ]))
                if interfaces_history_data:
                    interfaces_history_data.sort(key=lambda x: x['clock'])
                interfaces_dict = {'name': item['name'][:-(len(metrics_network_data) + 2)],
                                   'data': interfaces_history_data}
                interfaces_data.append(interfaces_dict)
        return interfaces_data if interfaces_data else []
    except Exception as e:
        logger.error(e)
        return []


def period_processed_data(data, top_count=None):
    processed_data = {}
    for item in data:
        if item['clock'] not in processed_data:
            processed_data[item['clock']] = []
        processed_data[item['clock']].append(item)
    for item, value in processed_data.items():
        value.sort(key=lambda x: int(x['value']), reverse=True)
        processed_data[item] = value[:top_count]
    return processed_data


def _get_dc_hub(self, customer):
    org_hub = OrgHub(customer)
    for dc_hub in org_hub.get_data_centers():
        yield dc_hub


def c02_emission_by_device_type(self, customer):
    try:
        result = defaultdict(Counter)
        for data_center in _get_dc_hub(self, customer):
            data_dict = data_center.sustainability.get_co2_emission_for_device_types()
            for device_type, values in data_dict.items():
                result[device_type].update(values)
        return result
    except Exception as e:
        logger.error(e)
        return []


def c02_emission_by_datacenter(self, customer):
    try:
        data = {}
        for data_center in _get_dc_hub(self, customer):
            data[data_center.name] = data_center.sustainability.get_co2_emission_summary()
        return data
    except Exception as e:
        logger.error(e)
        return []


def c02_emitted_top_tags(self, customer):
    try:
        dummy_tag = Tag(tag_name='Other')
        co2_emitted_by_tags = defaultdict(int)
        for data_center in _get_dc_hub(self, customer):
            data_center.sustainability.prefetch_tags()
            for device in data_center.sustainability.get_co2_emission_by_devices():
                tags = device.tags.all()
                for tag in tags:
                    co2_emitted_by_tags[tag.tag_name] += device.co2_emitted
                if not tags:
                    co2_emitted_by_tags[dummy_tag.tag_name] += device.co2_emitted

        sorted_tags = sorted(co2_emitted_by_tags.items(), key=lambda x: x[1], reverse=True)
        tags_list = [{'name': tag_name, 'co2_emitted': co2_emitted} for tag_name, co2_emitted in sorted_tags]
        return tags_list
    except Exception as e:
        logger.error(e)
        return []


def get_co2_record_for_all_accounts(customer):
    try:
        all_files_from_same_org = customer.users.all().values_list('id', flat=True)
        name_list = list(
            AWSCo2UploadedFile.objects.filter(
                status=0,
                created_by_id__in=all_files_from_same_org
            ).values_list('account_name', flat=True).distinct()
        )
        start_date = str(EDate().get_year_start_date())
        end_date = str(EDate())
        all_names_list = AWSCo2UploadedFile.objects.filter(status=0).filter(
            Q(account_name__in=name_list) | Q(aws_account__account_name__in=name_list)
        ).values_list('id', flat=True).distinct()
        emissions_data = AWSEmissionData.objects.filter(
            status=0,
            aws_data_file__in=all_names_list,
            date__range=(start_date, end_date)
        )
        result_dict = {}
        unique_accounts = set()
        for account_name in name_list:
            if emissions_data.filter(aws_data_file__account_name=account_name).count() > 1:
                account_emissions = (
                    emissions_data.filter(aws_data_file__account_name=account_name)
                    .values('account_id', 'emissions', 'service', 'geography', 'date')
                    .distinct()
                    .aggregate(total_emissions=Sum('emissions'))
                )
                total_emissions = account_emissions['total_emissions'] or 0
            else:
                total_emissions = emissions_data.filter(aws_data_file__account_name=account_name).aggregate(
                    total_emissions=Sum('emissions')
                )['total_emissions'] or 0
            result_dict[account_name] = total_emissions
            unique_accounts.add(account_name)
        total_emissions_all_accounts = sum(result_dict.values())
        for account_name in unique_accounts:
            result_dict.pop(account_name, None)
        result_dict['aws_total_co2'] = round(total_emissions_all_accounts, 3)
        result_dict['aws_total_account'] = len(unique_accounts)
        return result_dict
    except Exception as e:
        logger.error(e)
        return []


def c02_emission_by_private_cloud(self, customer):
    try:
        data = {}
        for data_center in _get_dc_hub(self, customer):
            for p_cloud in data_center.get_private_clouds():
                data[p_cloud.name] = p_cloud.sustainability.get_co2_emission_summary()
        return data
    except Exception as e:
        logger.error(e)
        return []


def get_co2_record_for_all_accounts(customer):
    try:
        all_files_from_same_org = customer.users.all().values_list('id', flat=True)
        name_list = list(
            AWSCo2UploadedFile.objects.filter(
                status=0,
                created_by_id__in=all_files_from_same_org
            ).values_list('account_name', flat=True).distinct()
        )
        start_date = str(EDate().get_year_start_date())
        end_date = str(EDate())
        all_names_list = AWSCo2UploadedFile.objects.filter(status=0).filter(
            Q(account_name__in=name_list) | Q(aws_account__account_name__in=name_list)
        ).values_list('id', flat=True).distinct()
        emissions_data = AWSEmissionData.objects.filter(
            status=0,
            aws_data_file__in=all_names_list,
            date__range=(start_date, end_date)
        )
        result_dict = {}
        unique_accounts = set()
        for account_name in name_list:
            if emissions_data.filter(aws_data_file__account_name=account_name).count() > 1:
                account_emissions = (
                    emissions_data.filter(aws_data_file__account_name=account_name)
                    .values('account_id', 'emissions', 'service', 'geography', 'date')
                    .distinct()
                    .aggregate(total_emissions=Sum('emissions'))
                )
                total_emissions = account_emissions['total_emissions'] or 0
            else:
                total_emissions = emissions_data.filter(aws_data_file__account_name=account_name).aggregate(
                    total_emissions=Sum('emissions')
                )['total_emissions'] or 0
            result_dict[account_name] = total_emissions
            unique_accounts.add(account_name)
        total_emissions_all_accounts = sum(result_dict.values())
        for account_name in unique_accounts:
            result_dict.pop(account_name, None)
        result_dict['aws_total_co2'] = round(total_emissions_all_accounts, 3)
        result_dict['aws_total_account'] = len(unique_accounts)
        return result_dict
    except Exception as e:
        logger.error(e)
        return []


def get_combined_co2_data(self, customer):
    try:
        private_cloud_data = c02_emission_by_private_cloud(self, customer)
        aws_data = get_co2_record_for_all_accounts(customer)
        combined_data = {
            "private_cloud": private_cloud_data,
            "aws": aws_data
        }
        return combined_data
    except Exception as e:
        logger.error(e)
        return []


def get_host_datacenter(customer):
    cloud_data = []
    try:
        colo_clouds = ColoCloud.objects.filter(customer=customer)
        for cloud in colo_clouds:
            cloud_stats = {
                'name': cloud.name,
                'Up': 0,
                'Down': 0,
                'Unknown': 0,
                'count': 0
            }

            cabinets = cloud.cabinets.filter(
                customers=customer,
                cabinet_type__cabinet_type__in=CABINET_VISIBLE_TO_CUSTOMER
            )

            pdus = PDU.objects.filter(
                cabinet__in=cabinets, customer=customer
            )
            assets_pdu_dict = get_status_count("PDU", pdus)
            cloud_stats['Up'] += assets_pdu_dict.get('active_count', 0)
            cloud_stats['Down'] += assets_pdu_dict.get('inactive_count', 0)
            cloud_stats['Unknown'] += assets_pdu_dict.get('unknown', 0)
            cloud_stats['count'] += assets_pdu_dict.get('count', 0)

            cabinets = cloud.cabinets.all()
            assets_cab_dict = get_asset_stat("cabinet", cabinets, 'is_allocated', False)
            cloud_stats['Up'] += assets_cab_dict.get('active_count', 0)
            cloud_stats['Down'] += assets_cab_dict.get('inactive_count', 0)
            cloud_stats['Unknown'] += assets_cab_dict.get('unknown', 0)
            cloud_stats['count'] += assets_cab_dict.get('count', 0)

            private_clouds = PrivateCloud.objects.filter(colocation_cloud=cloud, customer=customer)
            for private_cloud in private_clouds:
                attributes = ["switch", "load_balancer", "customdevice", "firewall", "storage_device", "mac_device", "servers", "bm_server"]
                for attribute_name in attributes:
                    attribute_value = getattr(private_cloud, attribute_name).all()
                    status_count = get_status_count("data", attribute_value)
                    cloud_stats['Up'] += status_count['active_count']
                    cloud_stats['Down'] += status_count['inactive_count']
                    cloud_stats['Unknown'] += status_count['unknown']
                    cloud_stats['count'] += status_count['count']

                if str(private_cloud.platform_type) == 'Nutanix':
                    prism = private_cloud.prisms.first()
                    if prism and 'cluster' in prism.components_to_discover:
                        clusters = prism.clusters.all()
                        virtual_machine_count = 0
                        host_count = 0
                        for cluster in clusters:
                            health = cluster.health_summary
                            virtual_machine_count += health.get('virtual_machine', {}).get('total', 0)
                            host_count += health.get('host', {}).get('total', 0)
                        cloud_stats['Up'] += virtual_machine_count
                        cloud_stats['count'] += virtual_machine_count
                        cloud_stats['Up'] += host_count
                        cloud_stats['count'] += host_count

                elif str(private_cloud.platform_type) == 'Hyperv':
                    hyperv_vm = HypervVM.objects.filter(cluster__private_cloud=private_cloud, is_visible=True)
                    status_count_vm = get_asset_stat("VM", hyperv_vm, 'status', 'Off')
                    if status_count_vm is not None:
                        cloud_stats['Up'] += status_count_vm.get('active_count', 0)
                        cloud_stats['Down'] += status_count_vm.get('inactive_count', 0)
                        cloud_stats['Unknown'] += status_count_vm.get('unknown', 0)
                        cloud_stats['count'] += status_count_vm.get('count', 0)

                elif str(private_cloud.platform_type) in ['VMware', 'ESXi']:
                    vmware_vm = VmwareVmMigration.objects.filter(cloud=private_cloud, is_visible=True)
                    status_count_vm = get_asset_stat("VM", vmware_vm, 'state', 'poweredOff')
                    if status_count_vm is not None:
                        cloud_stats['Up'] += status_count_vm.get('active_count', 0)
                        cloud_stats['Down'] += status_count_vm.get('inactive_count', 0)
                        cloud_stats['Unknown'] += status_count_vm.get('unknown', 0)
                        cloud_stats['count'] += status_count_vm.get('count', 0)

                elif str(private_cloud.platform_type) == 'vCloud Director':
                    vcloud_vm = VCloudVirtualMachines.objects.filter(cloud=private_cloud, is_visible=True)
                    status_count_vm = get_asset_stat("VM", vcloud_vm, 'power_state', 'POWERED_OFF')
                    if status_count_vm is not None:
                        cloud_stats['Up'] += status_count_vm.get('active_count', 0)
                        cloud_stats['Down'] += status_count_vm.get('inactive_count', 0)
                        cloud_stats['Unknown'] += status_count_vm.get('unknown', 0)
                        cloud_stats['count'] += status_count_vm.get('count', 0)

                elif str(private_cloud.platform_type) == 'OpenStack':
                    openstack_vm = OpenStackVmMigration.objects.filter(cloud__in=private_cloud, is_visible=True)
                    status_count_vm = get_asset_stat("VM", openstack_vm, 'last_known_state', 'SHUTOFF')
                    if status_count_vm is not None:
                        cloud_stats['Up'] += status_count_vm.get('active_count', 0)
                        cloud_stats['Down'] += status_count_vm.get('inactive_count', 0)
                        cloud_stats['Unknown'] += status_count_vm.get('unknown', 0)
                        cloud_stats['count'] += status_count_vm.get('count', 0)

                elif str(private_cloud.platform_type) == 'Custom':
                    custom_vms = CustomVirtualMachine.objects.filter(private_cloud=private_cloud)
                    status_count_vm = get_status_count("custom_vm", custom_vms)
                    if status_count_vm is not None:
                        cloud_stats['Up'] += status_count_vm.get('active_count', 0)
                        cloud_stats['Down'] += status_count_vm.get('inactive_count', 0)
                        cloud_stats['Unknown'] += status_count_vm.get('unknown', 0)
                        cloud_stats['count'] += status_count_vm.get('count', 0)

                elif str(private_cloud.platform_type) in ['Proxmox', 'G3 KVM']:
                    proxmox_g3kvm_vm = ProxmoxVM.objects.filter(cluster__private_cloud=private_cloud, is_visible=True)
                    status_count_vm = get_asset_stat("VM", proxmox_g3kvm_vm, 'status', 'stopped')
                    if status_count_vm is not None:
                        cloud_stats['Up'] += status_count_vm.get('active_count', 0)
                        cloud_stats['Down'] += status_count_vm.get('inactive_count', 0)
                        cloud_stats['Unknown'] += status_count_vm.get('unknown', 0)
                        cloud_stats['count'] += status_count_vm.get('count', 0)

            cloud_data.append(cloud_stats)
        return cloud_data
    except Exception as e:
        logger.error(e)
        return []


def get_host_cloudtype(customer):
    cloud_data = {}
    combined_data = []
    virtual_machine_count = 0
    host_count = 0

    try:
        private_clouds = PrivateCloud.objects.filter(customer=customer)

        for private_cloud in private_clouds:
            attributes = ["switch", "load_balancer", "customdevice", "firewall", "storage_device", "mac_device", "servers", "bm_server"]
            for attribute_name in attributes:
                attribute_value = getattr(private_cloud, attribute_name).all()
                status_count = get_status_count("data", attribute_value)
                cloud_name = private_cloud.platform_type
                if cloud_name not in cloud_data:
                    cloud_data[cloud_name] = {'name': '', 'active': 0, 'inactive': 0, 'unknown': 0, 'count': 0}
                cloud_data[cloud_name]['name'] = cloud_name
                cloud_data[cloud_name]['active'] += status_count['active_count']
                cloud_data[cloud_name]['inactive'] += status_count['inactive_count']
                cloud_data[cloud_name]['unknown'] += status_count['unknown']
                cloud_data[cloud_name]['count'] += status_count['count']

            if str(private_cloud.platform_type) == 'Nutanix':
                prism = private_cloud.prisms.first()
                if prism and 'cluster' in prism.components_to_discover:
                    clusters = prism.clusters.all()
                    for cluster in clusters:
                        health = cluster.health_summary
                        virtual_machine_count += health.get('virtual_machine', {}).get('total', 0)
                        host_count += health.get('host', {}).get('total', 0)
                cloud_name = private_cloud.platform_type
                if cloud_name not in cloud_data:
                    cloud_data[cloud_name] = {'active': 0, 'inactive': 0, 'unknown': 0, 'count': 0}
                cloud_data[cloud_name]['name'] = cloud_name
                cloud_data[cloud_name]['active'] += virtual_machine_count
                cloud_data[cloud_name]['count'] += virtual_machine_count
                cloud_data[cloud_name]['active'] += host_count
                cloud_data[cloud_name]['count'] += host_count

            if str(private_cloud.platform_type) == 'Hyperv':
                hyperv_vm = HypervVM.objects.filter(cluster__private_cloud__customer=customer.id, is_visible=True)
                status_count_vm = get_asset_stat("VM", hyperv_vm, 'status', 'Off')
                if status_count_vm is not None:
                    cloud_name = private_cloud.platform_type
                    if cloud_name not in cloud_data:
                        cloud_data[cloud_name] = {'active': 0, 'inactive': 0, 'unknown': 0, 'count': 0}
                    cloud_data[cloud_name]['active'] += status_count_vm['active_count']
                    cloud_data[cloud_name]['inactive'] += status_count_vm['inactive_count']
                    cloud_data[cloud_name]['unknown'] += status_count_vm.get('unknown', 0)
                    cloud_data[cloud_name]['count'] += status_count_vm['count']

            if str(private_cloud.platform_type) in ['VMware', 'ESXi']:
                vmware_vm = VmwareVmMigration.objects.filter(cloud=private_cloud, is_visible=True)
                status_count_vm = get_asset_stat("VM", vmware_vm, 'state', 'poweredOff')
                if status_count_vm is not None:
                    cloud_name = private_cloud.platform_type
                    if cloud_name not in cloud_data:
                        cloud_data[cloud_name] = {'active': 0, 'inactive': 0, 'unknown': 0, 'count': 0}
                    cloud_data[cloud_name]['active'] += status_count_vm['active_count']
                    cloud_data[cloud_name]['inactive'] += status_count_vm['inactive_count']
                    cloud_data[cloud_name]['unknown'] += status_count_vm.get('unknown', 0)
                    cloud_data[cloud_name]['count'] += status_count_vm['count']

            if str(private_cloud.platform_type) == 'vCloud Director':
                vcloud_vm = VCloudVirtualMachines.objects.filter(cloud=private_cloud, is_visible=True)
                status_count_vm = get_asset_stat("VM", vcloud_vm, 'power_state', 'POWERED_OFF')
                if status_count_vm is not None:
                    cloud_name = private_cloud.platform_type
                    if cloud_name not in cloud_data:
                        cloud_data[cloud_name] = {'active': 0, 'inactive': 0, 'unknown': 0, 'count': 0}
                    cloud_data[cloud_name]['active'] += status_count_vm['active_count']
                    cloud_data[cloud_name]['inactive'] += status_count_vm['inactive_count']
                    cloud_data[cloud_name]['unknown'] += status_count_vm.get('unknown', 0)
                    cloud_data[cloud_name]['count'] += status_count_vm['count']

            if str(private_cloud.platform_type) == 'OpenStack':
                openstack_vm = OpenStackVmMigration.objects.filter(cloud__in=private_cloud, is_visible=True)
                status_count_vm = get_asset_stat("VM", openstack_vm, 'last_known_state', 'SHUTOFF')
                if status_count_vm is not None:
                    cloud_name = private_cloud.platform_type
                    if cloud_name not in cloud_data:
                        cloud_data[cloud_name] = {'active': 0, 'inactive': 0, 'unknown': 0, 'count': 0}
                    cloud_data[cloud_name]['active'] += status_count_vm['active_count']
                    cloud_data[cloud_name]['inactive'] += status_count_vm['inactive_count']
                    cloud_data[cloud_name]['unknown'] += status_count_vm.get('unknown', 0)
                    cloud_data[cloud_name]['count'] += status_count_vm['count']

            if str(private_cloud.platform_type) == 'Custom':
                custom_vms = CustomVirtualMachine.objects.filter(private_cloud=private_cloud)
                status_count_vm = get_status_count("custom_vm", custom_vms)
                if status_count_vm is not None:
                    cloud_name = private_cloud.platform_type
                    if cloud_name not in cloud_data:
                        cloud_data[cloud_name] = {'active': 0, 'inactive': 0, 'unknown': 0, 'count': 0}
                    cloud_data[cloud_name]['active'] += status_count_vm['active_count']
                    cloud_data[cloud_name]['inactive'] += status_count_vm['inactive_count']
                    cloud_data[cloud_name]['unknown'] += status_count_vm.get('unknown', 0)
                    cloud_data[cloud_name]['count'] += status_count_vm['count']

            if str(private_cloud.platform_type) in ['Proxmox', 'G3 KVM']:
                proxmox_g3kvm_vm = ProxmoxVM.objects.filter(
                    cluster__private_cloud__customer=customer.id,
                    cluster__private_cloud__platform_type__in=['Proxmox', 'G3 KVM'],
                    is_visible=True
                )
                status_count_vm = get_asset_stat("VM", proxmox_g3kvm_vm, 'status', 'stopped')
                if status_count_vm is not None:
                    cloud_name = private_cloud.platform_type
                    if cloud_name not in cloud_data:
                        cloud_data[cloud_name] = {'active': 0, 'inactive': 0, 'unknown': 0, 'count': 0}
                    cloud_data[cloud_name]['active'] += status_count_vm['active_count']
                    cloud_data[cloud_name]['inactive'] += status_count_vm['inactive_count']
                    cloud_data[cloud_name]['unknown'] += status_count_vm.get('unknown', 0)
                    cloud_data[cloud_name]['count'] += status_count_vm['count']

        combined_data.append(cloud_data)
        assets_stats = []

        assets_azure_vm_dict = {}
        assets_aws_vm_dict = {}
        assets_gcp_vm_dict = {}
        assets_oracle_vm_dict = {}

        try:
            azure_vm = AzureVM.objects.filter(account__customer=customer)
            assets_azure_vm_dict = get_asset_stat("VM", azure_vm, 'VM stopped')
        except Exception as e:
            logger.error('Not able to fetch Azure vms -> {}'.format(e))

        try:
            aws_vm = AwsVirtualMachine.objects.filter(account__customer=customer, account__service_mesh=False)
            assets_aws_vm_dict = get_asset_stat("VM", aws_vm, 'stopped')
        except Exception as e:
            logger.error('Not able to fetch AWS vms -> {}'.format(e))

        gcp_vm = GCPInstance.objects.filter(account__customer=customer)
        assets_gcp_vm_dict = get_asset_stat("VM", gcp_vm, 'status', 'TERMINATED')

        oracle_vm = OCIResourceVM.objects.filter(account__customer=customer)
        assets_oracle_vm_dict = get_asset_stat("VM", oracle_vm, 'STOPPED')

        assets_vm_dict = defaultdict(lambda: defaultdict(int))

        assets_vm_dict['AWS']['name'] = 'AWS'
        assets_vm_dict['AWS']['active'] = assets_aws_vm_dict.get('active_count', 0)
        assets_vm_dict['AWS']['inactive'] = assets_aws_vm_dict.get('inactive_count', 0)
        assets_vm_dict['AWS']['unknown'] = assets_aws_vm_dict.get('unknown_count', 0)
        assets_vm_dict['AWS']['count'] = assets_aws_vm_dict.get('count', 0)

        assets_vm_dict['Azure']['name'] = 'Azure'
        assets_vm_dict['Azure']['active'] = assets_azure_vm_dict.get('active_count', 0)
        assets_vm_dict['Azure']['inactive'] = assets_azure_vm_dict.get('inactive_count', 0)
        assets_vm_dict['Azure']['unknown'] = assets_azure_vm_dict.get('unknown_count', 0)
        assets_vm_dict['Azure']['count'] = assets_azure_vm_dict.get('count', 0)

        assets_vm_dict['GCP']['name'] = 'GCP'
        assets_vm_dict['GCP']['active'] = assets_gcp_vm_dict.get('active_count', 0)
        assets_vm_dict['GCP']['inactive'] = assets_gcp_vm_dict.get('inactive_count', 0)
        assets_vm_dict['GCP']['unknown'] = assets_gcp_vm_dict.get('unknown_count', 0)
        assets_vm_dict['GCP']['count'] = assets_gcp_vm_dict.get('count', 0)

        assets_vm_dict['OCI']['name'] = 'OCI'
        assets_vm_dict['OCI']['active'] = assets_oracle_vm_dict.get('active_count', 0)
        assets_vm_dict['OCI']['inactive'] = assets_oracle_vm_dict.get('inactive_count', 0)
        assets_vm_dict['OCI']['unknown'] = assets_oracle_vm_dict.get('unknown_count', 0)
        assets_vm_dict['OCI']['count'] = assets_oracle_vm_dict.get('count', 0)

        for platform_stats in assets_vm_dict.values():
            assets_stats.append(platform_stats)

        combined_data.append(assets_stats)
        return combined_data

    except Exception as e:
        logger.error(e)
        return []


def get_host_tag(customer):
    try:
        tag_device_data = []
        all_tags = Tag.objects.filter(customer=customer)
        all_models = [
            ('switch_tags', 'Switch'), ('firewall_tags', 'Firewall'), ('loadbalancer_tags', 'Load Balancer'),
            ('storagedevice_tags', 'Storage Device'), ('server_tags', 'Server'), ('pdu_tags', 'PDU'),
            ('macdevice_tags', 'Mac Device'), ('databaseserver_tags', 'Database Server'), ('customdevice_tags', 'CustomDevice'),
            ('cabinet_tags', 'Cabinet')
        ]
        if all_tags is not None:
            for tag in all_tags:
                for model_name, model_display_name in all_models:
                    related_model_queryset = getattr(tag, model_name).all()
                    tag_data = {'tag_name': tag.tag_name}
                    if model_display_name == 'CustomDevice':
                        asset_other_dict = get_other_device_status_count(related_model_queryset, "data")
                        tag_data['status_counts'] = asset_other_dict

                    elif model_display_name == 'Cabinet':
                        data = get_asset_stat("data", related_model_queryset)
                        tag_data['status_counts'] = data

                    else:
                        data = get_status_count("data", related_model_queryset)
                        tag_data['status_counts'] = data

                    tag_device_data.append(tag_data)

        return tag_device_data
    except Exception as e:
        logger.error(e)
        return []


def get_timezone(self):
    cookie_tz = self.request.COOKIES.get('unity-timezone')
    if cookie_tz:
        return ast.literal_eval(urllib.unquote(cookie_tz))


def get_items_latest_values(item_ids, customer):
    zabbix_db_ip = customer.zabbixcustomer.zabbix_instance.ip_address
    item_list = []
    latest_value = None
    for item_id in item_ids:
        item_obj = ZabbixItems.objects.using(zabbix_db_ip).get(item_id=item_id)
        history_object = item_obj.history_obj
        latest_history = history_object.objects.using(zabbix_db_ip).filter(item=item_id).annotate(
            max_clock=Max('clock'),
            max_ns=Max('ns')
        ).filter(clock=F('max_clock'), ns=F('max_ns')).first()
        if latest_history:
            if isinstance(latest_history.value, (int, float)):
                latest_value = round(float(latest_history.value), 2)
        data_dict = {
            'itemid': item_id,
            'name': item_obj.name,
            'latest_value': latest_value,
            'unit': item_obj.unit
        }
        item_list.append(data_dict)
    return item_list

def region_match(regions, customer):
    # Matching the regions using the keys and values
    # Match AWS regions
    from custom_widget.oci_region import Region as oci_region
    from cloud.AWSAdapter.utils import REGIONS as aws_region

    for aws_region_data in aws_region:
        for region in regions:
            if aws_region_data["key"] == region:
                return aws_region_data["key"], aws_region_data["value"]

    # Match OCI regions
    for oci_region_data in oci_region:
        for region in regions:
            if oci_region_data["display"] == region:
                return oci_region_data["display"], oci_region_data["value"]

    # Match Azure regions
    for azure_location in AzureGlobalLocations.objects.all():
        for region in regions:
            if azure_location.short_name == region:
                print(azure_location.name, azure_location.short_name)
                return azure_location.name, azure_location.short_name

    # Match GCP regions
    for gcp_region in [str(region) for region in GCPResource.objects.filter(account__customer=customer).exclude(region__isnull=True).exclude(region__exact="").values_list('region', flat=True).distinct()]:
        for region in regions:
            if gcp_region == region:
                return gcp_region, gcp_region
    
    return None
