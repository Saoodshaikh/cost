from __future__ import unicode_literals
import logging
from cloud.gcp.models import GCPAccount
from cloud.oci_cloud.models import OCIAccount
import pytz
import calendar
logger = logging.getLogger(__name__)
from django.utils import timezone
from django.conf import settings
from app.Utils.utility import generate_uuid
from django.db import models
from django.db.models.signals import post_save
from django.dispatch import receiver
from datetime import datetime, timedelta
from django.contrib.postgres.fields import ArrayField
from django.contrib.postgres.fields import JSONField
from cloud.AWSAdapter.models import AWSAccount
from cloud.AzureAdapter.models import AzureAccount
from .utils import (
    aws_account_total_cost, aws_region, aws_resource_count_by_type, azure_account_total_cost, azure_region,
    azure_resource_count_by_type, azure_tag, c02_emission_by_datacenter, c02_emission_by_device_type,
    c02_emitted_top_tags, cost_by_region, cost_by_service, count_alert, device_by_os_type_data, gcp_account_total_cost, gcp_tag,
    get_assets_count, get_assets_stat, get_cloud, get_combined_co2_data, get_current_cloud_cost,
    get_host_cloudtype, get_host_datacenter, get_host_tag, metrice_network, oci_account_total_cost, oci_region,
    oci_resource_count_by_type, oci_tag, private_region, private_tags, tag_device, get_datacenter,
    device_by_os_version_data, metrice_network_period, metrice_data_latest, metrice_data_period,
    get_metric_cpu_memory_utilization_data_period, metrice_network_by_group, metrice_network_by_group_period,
    get_items_latest_values,gcp_resource_count_by_type,gcp_region
)
from collections import defaultdict
from app.common.utils import Device
from app.user2.models import User


class Widget(models.Model):
    WIDGET_CHOICES = [
        ('host_availability', 'Host Availability'),
        ('cloud', 'Cloud'),
        ('infra_summary', 'Infra Summary'),
        ('cloud_cost', 'Cloud Cost'),
        ('alerts', 'Alerts'),
        ('sustainability', 'Sustainability'),
        ('metrices', 'Metrices'),
        ('device_by_os', 'Device By OS'),
    ]

    CLOUD_CHOICES = [
        ('public_cloud', 'Public Cloud'),
        ('private_cloud', 'Private Cloud'),
    ]

    PUBLIC_CLOUD = [
        ('AWS', 'AWS'),
        ('AZURE', 'Azure'),
        ('GCP', 'GCP'),
        ('OCI', 'OCI')
    ]

    PRIVATE_CLOUD = [
        ('OpenStack', 'OpenStack'),
        ('VMware', 'VMware vCenter'),
        ('United Private Cloud vCenter', 'VMware vCenter'),
        ('ESXi', 'ESXi'),
        ('Custom', 'Custom'),
        ('vCloud Director', 'VMware vCloud'),
        ('Proxmox', 'Proxmox'),
        ('G3 KVM', 'G3 KVM'),
        ('Hyperv', 'Hyperv'),
        ('Nutanix', 'Nutanix')
    ]

    HOST_AVAILABILITY_GROUP_CHOICES = [
        ('device_type', 'Device Type'),
        ('datacenter', 'Datacenter'),
        ('cloud_type', 'Cloud Type'),
        ('status', 'Status'),
        ('tags', 'Tags')
    ]

    CLOUD_GROUP_CHOICES = [
        ('cloud_type', 'Cloud Type'),
        ('regions', 'Regions'),
        ('resource_types', 'Resource Types'),
        ('tags', 'Tags'),
        ('locations', 'Locations')
    ]

    INFRA_SUMMARY_CHOICES = [
        ('device_type', 'Device Type'),
        ('datacenter', 'Datacenter'),
        ('cloud_type', 'Cloud Type'),
        ('tags', 'Tags')
    ]

    CLOUD_COST_CHOICES = [
        ('cloud_type', 'Cloud Type'),
        ('regions', 'Regions'),
        ('resource_type', 'Resource Type'),
        ('account_name', 'Account Name'),
        ('service', 'Service')
    ]

    FILTER_CHOICES = [
        ('top', 'Top'),
        ('custom', 'Custom'),
        ('metric', 'Metric'),
    ]

    ALERTS_CHOICES = [
        ('alert_source', 'Alert Source'),
        ('severity', 'Severity'),
        ('device_type', 'Device Type'),
        ('datacenter', 'Datacenter'),
        ('cloud_type', 'Cloud Type'),
        ('status', 'Status'),
    ]

    SUSTAINABILITY_CHOICES = [
        ('device_type', 'Device Type'),
        ('datacenter', 'Datacenter'),
        ('cloud_type', 'Cloud Type'),
        ('tags', 'Tags'),
    ]

    METRICES_CHOICES = [
        # ('top_10_cpu_hosts', 'Top 10 CPU Hosts'),
        # ('top_10_memory_hosts', 'Top 10 Memory Hosts'),
        # ('top_10_storage_hosts', 'Top 10 Storage Hosts'),
        # ('top_10_network_traffic_hosts', 'Top 10 Network Traffic Hosts'),
        ('devices', 'Devices'),
        ('interfaces', 'Interfaces'),
    ]

    METRICS_NETWORK_DATA = [
        ("receive", "Receive"),
        ("transmit", "Transmit"),
        ("bandwidth", "Bandwidth"),
        ("speed", "Speed"),
        ("inbound_error", "Inbound Error"),
        ("outbound_error", "Outbound Error"),
        ("inbound_discard", "Inbound Discard"),
        ("outbound_discard", "Outbound Discard"),
    ]

    VIEW_BY_CHOICES = [
        ("aggregate", "Aggregate"),
        ("average", "Average"),
    ]

    METRICS_GRAPH_TYPE = [
        ("cpu", "CPU"), ("memory", "Memory"),
        ("storage", "Storage"), ("network", "Network")
    ]

    DEVICE_BY_OS_TYPE_CHOICES = [
        ('os_type', 'OS Type'),
        ('os_version', 'OS Version'),
    ]

    GROUP_BY_CHOICES = (
        HOST_AVAILABILITY_GROUP_CHOICES
        + CLOUD_GROUP_CHOICES
        + INFRA_SUMMARY_CHOICES
        + CLOUD_COST_CHOICES
        + ALERTS_CHOICES
        + SUSTAINABILITY_CHOICES
        + DEVICE_BY_OS_TYPE_CHOICES
    )
    GROUP_BY_CHOICES_CLOUD = PUBLIC_CLOUD + PRIVATE_CLOUD
    uuid = models.UUIDField(default=generate_uuid)
    name = models.CharField(max_length=100)
    widget_type = models.CharField(max_length=64, choices=WIDGET_CHOICES)
    cloud = models.CharField(max_length=64, choices=CLOUD_CHOICES, null=True)
    platform_type = ArrayField(models.CharField(max_length=50, choices=GROUP_BY_CHOICES_CLOUD), null=True, blank=True)
    group_by = models.CharField(max_length=64, choices=GROUP_BY_CHOICES, null=True)
    created_by = models.ForeignKey(User, null=True, blank=True, related_name='created_widgets')
    user = models.ForeignKey('user2.User', on_delete=models.SET_NULL, null=True, blank=True)
    status = models.BooleanField(default=False)
    created_at = models.DateTimeField(editable=False, default=timezone.now)
    last_execution = models.DateTimeField(null=True, blank=True)
    customer = models.ForeignKey('organization.Organization', null=False, blank=False)
    position = models.IntegerField(null=True, blank=True)
    filter_by = models.CharField(max_length=64, choices=FILTER_CHOICES, null=True)
    graph_type = models.CharField(max_length=50, choices=METRICS_GRAPH_TYPE, null=True, blank=True)
    period = models.CharField(max_length=50, default="latest")
    period_hour = models.IntegerField(null=True, blank=True)
    period_min = models.IntegerField(null=True, blank=True)
    view_by = models.CharField(max_length=100, choices=VIEW_BY_CHOICES, null=True)
    metrics_network_data = models.CharField(max_length=100, null=True, choices=METRICS_NETWORK_DATA)
    device_type = models.CharField(max_length=100, null=True, blank=True)
    network_group_by = models.CharField(max_length=20, choices=METRICES_CHOICES, null=True, blank=True)
    devices = ArrayField(models.CharField(max_length=100), null=True, blank=True)
    top_count = models.IntegerField(null=True, blank=True)
    data = JSONField(null=True)
    device_items = JSONField(null=True)
    group_by_filter = ArrayField(models.CharField(max_length=100), default=['all'])
    
    def __str__(self):
        return self.name

    def update_last_execution(self, last_execution):
        self.last_execution = last_execution
        self.save()

    def save(self, *args, **kwargs):
        if not self.id:
            max_position = Widget.objects.filter(customer=self.customer).aggregate(models.Max('position'))['position__max']
            self.position = (max_position or 0) + 1
        self.data = self.get_data()
        super(Widget, self).save(*args, **kwargs)


    @property
    def organization_id(self):
        return self.customer.id

    def get_data(self):
        result = []
        if self.widget_type in 'infra_summary':

            if self.group_by == 'cloud_type':
                cloud_type = []
                cloud = get_cloud(self.customer)
                if cloud:
                    if self.group_by_filter != ["all"]:
                        filter_lower = [name.lower() for name in self.group_by_filter]
                        filtered_data = [data for data in cloud if data['name'].lower() in filter_lower]
                        
                        result = []
                        for data in filtered_data:
                            result.append(data)
                        return result
                    else:
                        return cloud


            if self.group_by == 'device_type':
                device_type = []
                devices = get_assets_count(self.customer)
                
                if devices:
                    for key, value in devices.items():
                        device_type.append({"name": key, "count": value["count"]})

                device_type = [entry for entry in device_type if entry['count'] > 0]
                if device_type:
                    if self.group_by_filter != ["all"]:
                        filter_lower = [name.lower() for name in self.group_by_filter]
                        filtered_data = [data for data in device_type if data['name'].lower() in filter_lower]
                        
                        result = []
                        for data in filtered_data:
                            result.append(data)
                        return result
                    else:
                        return device_type

            if self.group_by == 'datacenter':
                datacenters = get_datacenter(self.customer)
                new_data = []
                for i in datacenters:
                    new_entry = {
                        "name": i['name'],
                        "count": (
                            i['host_count']
                            + i["virtual_machine_count"]
                            + i["total_device_count"]
                            + i["cabinet_count"]
                            + i["pdu_count"]
                        )
                    }
                    new_data.append(new_entry)

                new_data = [entry for entry in new_data if entry['count'] > 0]
                if new_data:
                    if self.group_by_filter != ["all"]:
                        filter_lower = [name.lower() for name in self.group_by_filter]
                        filtered_data = [data for data in new_data if data['name'].lower() in filter_lower]
                        
                        result = []
                        for data in filtered_data:
                            result.append(data)
                        return result
                    else:
                        return new_data


            if self.group_by == 'tags':
                tags = []
                data = tag_device(self.customer)
                if data:
                    for key, value in data.items():
                        tags.append({"name": key, "count": value})

                    if tags:
                        if self.group_by_filter != ["all"]:
                            filter_lower = [name.lower() for name in self.group_by_filter]
                            filtered_data = [data for data in tags if data['name'].lower() in filter_lower]
                            
                            result = []
                            for data in filtered_data:
                                result.append(data)
                            return result
                        else:
                            return tags

        if self.widget_type == 'host_availability':
            if self.group_by == 'device_type':
                status_data = get_assets_stat(self.customer)
                for entry in status_data:
                    entry['name'] = entry.pop('name')
                    entry['Up'] = entry.pop('active_count', 0)
                    entry['Down'] = entry.pop('inactive_count', 0)
                    entry['Unknown'] = entry.pop('unknown', 0)

                status_data = [entry for entry in status_data if entry['count'] > 0]
                if status_data:
                    name_mapping = {
                        "Switch": "switch",
                        "Cabinet": "cabinet",
                        "Firewall": "firewall",
                        "LoadBalancer": "load_balancer",
                        "StorageDevice": "storage_device",
                        "MacDevice": "mac_device",
                        "BMServer": "bm_server",
                        "PDU": "PDU",
                        "VM": "VM",
                        "CustomDevice": "URL",
                        "Pod": "pod",
                        "Hypervisor": "hypervisor"
                    }
                    
                    if self.group_by_filter != ["all"]:
                        filter_lower = [name_mapping[name] for name in self.group_by_filter if name in name_mapping]
                        filtered_data = [data for data in status_data if data['name'] in filter_lower]
                        result = []
                        for data in filtered_data:
                            mapped_name = name_mapping.get(data['name'], data['name'])
                            data['name'] = mapped_name
                            result.append(data)
                        return result
                    else:
                        result = []
                        for data in status_data:
                            mapped_name = name_mapping.get(data['name'], data['name'])
                            data['name'] = mapped_name
                            result.append(data)
                        return result
                        
            if self.group_by == 'status':
                status_data = get_assets_stat(self.customer)
                status = []
                active_count = 0
                inactive_count = 0
                unknown_count = 0

                if status_data is not None:
                    for status_item in status_data:
                        active_count += status_item.get('active_count', 0)
                        inactive_count += status_item.get('inactive_count', 0)
                        unknown_count += status_item.get('unknown', 0)

                    device_status = {
                        'Up': active_count,
                        'Down': inactive_count,
                        'Unknown': unknown_count
                    }
                    for key, value in device_status.items():
                        if key in self.group_by_filter:
                            status.append({"name": key, "count": value})
                return status


            if self.group_by == 'datacenter':
                datacenter = get_host_datacenter(self.customer)
                datacenter = [entry for entry in datacenter if entry['count'] > 0]
                if datacenter:
                    if self.group_by_filter != ["all"]:
                        filter_lower = [name for name in self.group_by_filter]
                        filtered_data = [data for data in datacenter if data['name'] in filter_lower]
                        
                        result = []
                        for data in filtered_data:
                            result.append(data)
                        return result
                    else:
                        return datacenter

            if self.group_by == 'cloud_type':
                cloud_type = get_host_cloudtype(self.customer)
                flat_list = []
                for item in cloud_type:
                    if isinstance(item, list):
                        flat_list.extend(item)
                    else:
                        for sub_item in item.values():
                            flat_list.append(sub_item)

                field_mapping = {
                    "count": "count",
                    "active": "Up",
                    "inactive": "Down",
                    "unknown": "Unknown"
                }

                transformed_data = []
                for entry in flat_list:
                    transformed_entry = {field_mapping.get(key, key): value for key, value in entry.items()}
                    transformed_data.append(transformed_entry)

                if transformed_data:
                    if self.group_by_filter != ["all"]: 
                        filter_lower = [name.lower() for name in self.group_by_filter]
                        filtered_data = [data for data in transformed_data if data['name'].lower() in filter_lower]
                        return filtered_data
                    else:
                        return transformed_data

            if self.group_by == 'tags':
                data = get_host_tag(self.customer)
                tag_counts = {}

                for item in data:
                    tag_name = item["tag_name"]
                    status_counts = item["status_counts"]
                    if tag_name not in tag_counts:
                        tag_counts[tag_name] = {
                            "name": tag_name,
                            "Up": status_counts.get("active_count", 0),
                            "Down": status_counts.get("inactive_count", 0),
                            "Unknown": status_counts.get("unknown", 0),
                            "count": status_counts.get("count", 0)
                        }
                    else:
                        tag_counts[tag_name]["Up"] += status_counts.get("active_count", 0)
                        tag_counts[tag_name]["Down"] += status_counts.get("inactive_count", 0)
                        tag_counts[tag_name]["Unknown"] += status_counts.get("unknown", 0)
                        tag_counts[tag_name]["count"] += status_counts.get("count", 0)
                    result = [tag for tag in tag_counts.values() if tag["count"] > 0]

                if result:
                    if self.group_by_filter != ["all"]:
                        filter_lower = [name.lower() for name in self.group_by_filter]
                        filtered_data = [data for data in result if data['name'].lower() in filter_lower]
                        
                        result = []
                        for data in filtered_data:
                            result.append(data)
                        return result
                    else:
                        return result

        if self.widget_type == 'alerts':
            count = self.group_by
            alert_data = count_alert(count, self.customer)
            
            keys_to_replace = ['alert_source', 'severity', 'device_type', 'datacenter','private_cloud']

            def replace_with_name(item):
                for key in keys_to_replace:
                    if key in item:
                        item['name'] = item.pop(key)
                        break
                return item

            data = [replace_with_name(item) for item in alert_data]

            if data:
                if self.group_by_filter != ["all"]:
                    filter_lower = [name.lower() for name in self.group_by_filter]
                    filtered_data = [data for data in data if data['name'].lower() in filter_lower]
                    result = []
                    for data in filtered_data:
                        result.append(data)
                    return result
                else:
                    return data

        if self.widget_type == 'device_by_os':
            if self.group_by == 'os_type':
                os = []
                result = device_by_os_type_data(self.customer, self.created_by)
                if result:
                    for key, value in result.items():
                        os.append({"name": key, "count": value})
                    
                    if os:
                        if self.group_by_filter != ["all"]:
                            filter_lower = [name.lower() for name in self.group_by_filter]
                            filtered_data = [
                                data for data in os 
                                if data['name'] and data['name'].lower() in filter_lower
                            ]
                            result = []
                            for data in filtered_data:
                                result.append(data)
                            return result
                        else:
                            return os

            if self.group_by == 'os_version':
                os = []
                result = device_by_os_version_data(self.customer, self.created_by)
                if result:
                    for key, value in result.items():
                        os.append({"name": key, "count": value})
                    if os:
                        if self.group_by_filter != ["all"]:
                            filter_lower = [name.lower() for name in self.group_by_filter]
                            filtered_data = [
                                data for data in os 
                                if data['name'] and data['name'].lower() in filter_lower
                            ]
                            result = []
                            for data in filtered_data:
                                result.append(data)
                            return result
                        else:
                            return os

        if self.widget_type == 'cloud_cost':
            if self.group_by == 'cloud_type':
                data = get_current_cloud_cost(self, self.customer)
                if data:
                    if self.group_by_filter != ["all"]:
                        filter_lower = [name.lower() for name in self.group_by_filter]
                        filtered_data = [data for data in data if data['name'].lower() in filter_lower]
                        result = []
                        for data in filtered_data:
                            result.append(data)
                        return result
                    else:
                        return data

            if self.group_by == 'account_name':
                data = []
                data.append(gcp_account_total_cost(self.customer))
                data.append(oci_account_total_cost(self.customer))
                data.append(aws_account_total_cost(self.customer))
                data.append(azure_account_total_cost(self.customer))

                if data:
                    flattened_data = []
                    for item in data:
                        if isinstance(item, dict):
                            flattened_data.append(item)
                        elif isinstance(item, list):
                            for subitem in item:
                                flattened_data.append(subitem)
                if flattened_data:
                    if self.group_by_filter != ["all"]:
                        filtered_data = [data for data in flattened_data if data['name'] in self.group_by_filter]
                        result = []
                        for data in filtered_data:
                            result.append(data)
                        return result
                    else:
                        return flattened_data

            if self.group_by == 'regions':
                data = []
                result = []
                region_counts = {}
                data.append(cost_by_region(self.customer))
                if data:
                    for sublist in data:
                        for inner_list in sublist:
                            for sub_inner_list in inner_list:
                                for item in sub_inner_list:
                                    region_name = item["region"]
                                    region_count = item["amount"]
                                    if region_name in region_counts:
                                        region_counts[region_name] += region_count
                                    else:
                                        region_counts[region_name] = region_count

                    extracted_data = [{"name": region, "count": round(count, 2)} for region, count in region_counts.items()]
                    extracted_data = [entry for entry in extracted_data if entry['count'] > 0]
                    if extracted_data:
                        for data in extracted_data:
                            if self.group_by_filter != ["all"]:
                                from .utils import region_match
                                region_match_result = region_match(self.group_by_filter, self.customer)
                                if region_match_result:
                                    key, value = region_match_result
                                    if data['name'] and value and data['name'].lower() == value.lower():
                                        result.append({'name': key, 'count': data['count']})
                                
                            else:
                                print("Region match not found.")
                                return []
                        else:
                            print("Returning all extracted data.")
                            return extracted_data

            if self.group_by == 'service':
                result = []
                data = []
                service_counts = {}
                data.append(cost_by_service(self.customer))
                if data:
                    for sublist in data:
                        for inner_list in sublist:
                            for sub_inner_list in inner_list:
                                for item in sub_inner_list:
                                    service_name = item["service"]
                                    service_count = item["amount"]
                                    if service_name in service_counts:
                                        service_counts[service_name] += service_count
                                    else:
                                        service_counts[service_name] = service_count

                    extracted_data = [{"name": service, "count": round(count, 2)} for service, count in service_counts.items()]
                    extracted_data = [entry for entry in extracted_data if entry['count'] > 0]
                    if extracted_data:
                        if self.group_by_filter != ["all"]:
                            filter_lower = [name.lower() for name in self.group_by_filter]
                            filtered_data = [
                                data for data in extracted_data 
                                if data['name'] and data['name'].lower() in filter_lower
                            ]
                            result = []
                            for data in filtered_data:
                                result.append(data)
                            return result
                        else:
                            return extracted_data

        if self.widget_type == 'cloud':
            if self.cloud == 'public_cloud':
                if self.group_by == 'cloud_type':
                    cloud_data = []
                    for cloud_type in self.platform_type:
                        count = 0
                        if cloud_type == 'AWS':
                            aws_accounts = AWSAccount.objects.filter(customer=self.customer)
                            if aws_accounts:
                                count = sum(int(account.resources.all().count()) for account in aws_accounts)
                        elif cloud_type == 'AZURE':
                            azure_accounts = AzureAccount.objects.filter(customer=self.customer)
                            if azure_accounts:
                                count = sum(int(account.resources.all().count()) for account in azure_accounts)
                        elif cloud_type == 'OCI':
                            oci_accounts = OCIAccount.objects.filter(customer=self.customer)
                            if oci_accounts:
                                count = sum(int(account.resources.all().count()) for account in oci_accounts)
                        elif cloud_type == 'GCP':
                            gcp_accounts = GCPAccount.objects.filter(customer=self.customer)
                            if gcp_accounts:
                                count = sum(int(account.resources.all().count()) for account in gcp_accounts)
                        cloud_data.append({'name': cloud_type.upper(), 'count': count})
                    return cloud_data

                if self.group_by == 'resource_types':
                    merged_data = {}

                    for cloud_type in self.platform_type:
                        if cloud_type == 'AWS':
                            aws_data = aws_resource_count_by_type(self.customer)
                            if aws_data:
                                for entry in aws_data:
                                    name = entry["name"]
                                    count = entry["resource_count"]
                                    service = entry["service"]
                                    resource_name = name[0] if isinstance(name, list) else name
                                    merged_data[(resource_name, service)] = merged_data.get((resource_name, service), 0) + count
                        elif cloud_type == 'AZURE':
                            azure_data = azure_resource_count_by_type(self.customer)
                            if azure_data:
                                for entry in azure_data:
                                    name = entry["name"]
                                    count = entry["resource_count"]
                                    service = entry["display_name"]
                                    resource_name = name[0] if isinstance(name, list) else name
                                    merged_data[(resource_name, service)] = merged_data.get((resource_name, service), 0) + count

                        elif cloud_type == 'OCI':
                            oci_data = oci_resource_count_by_type(self.customer)
                            if oci_data:
                                for entry in oci_data:
                                    name = entry["name"]
                                    count = entry["resource_count"]
                                    service = entry["display_name"]
                                    resource_name = name[0] if isinstance(name, list) else name
                                    merged_data[(resource_name, service)] = merged_data.get((resource_name, service), 0) + count

                        elif cloud_type == 'GCP':
                            gcp_data = gcp_resource_count_by_type(self.customer)
                            if gcp_data:
                                for entry in gcp_data:
                                    name = entry["name"]
                                    count = entry["resource_count"]
                                    service = entry["service"]
                                    resource_name = name[0] if isinstance(name, list) else name
                                    merged_data[(resource_name, service)] = merged_data.get((resource_name, service), 0) + count

                    if merged_data:
                        result = [{'name': [name], 'count': count, 'servie': service} for (name, service), count in merged_data.items()]
                        if result:
                            if self.group_by_filter != ["all"]:
                                filter_lower = [name.lower() for name in self.group_by_filter]
                                filtered_data = [
                                    data for data in result 
                                    if any(name.lower() in filter_lower for name in data['name'])
                                ]
                                result = []
                                for data in filtered_data:
                                    result.append(data)
                                return result
                            else:
                                return result


                if self.group_by == 'regions':
                    merged_data = {}

                    for cloud_type in self.platform_type:
                        if cloud_type == 'AZURE':
                            results = azure_region(self.customer)
                        elif cloud_type == 'AWS':
                            results = aws_region(self.customer)
                        elif cloud_type == 'OCI':
                            results = oci_region(self.customer)
                        elif cloud_type == 'GCP':
                            results = gcp_region(self.customer)

                        if results:
                            for item in results:
                                name = item['name']
                                count = item['count']
                                merged_data[name] = merged_data.get(name, 0) + count

                    result = [{'name': name, 'count': count} for name, count in merged_data.items()]
                    if result:
                        if self.group_by_filter != ["all"]:
                            filter_lower = [name.lower() for name in self.group_by_filter]
                            filtered_data = [data for data in result if data['name'].lower() in filter_lower]
                            results = []
                            print(filtered_data)
                            for data in filtered_data:
                                results.append(data)
                            return results
                        else:
                            return result

                if self.group_by == 'tags':
                    data = []

                    for cloud_type in self.platform_type:
                        if cloud_type == 'OCI':
                            data.append(oci_tag(self.customer))

                        elif cloud_type == 'GCP':
                            data.append(gcp_tag(self.customer))

                        elif cloud_type == 'AZURE':
                            data.append(azure_tag(self.customer))

                    if data:
                        single_list = []
                        for item in data:
                            single_list.extend(item.items())
                        data_dicts = [{"name": name, "count": count} for name, count in single_list]
                        if data_dicts:
                            if self.group_by_filter != ["all"]:
                                filter_lower = [name.lower() for name in self.group_by_filter]
                                filtered_data = [data for data in data_dicts if data['name'].lower() in filter_lower]
                                result = []
                                for data in filtered_data:
                                    result.append(data)
                                return result
                            else:
                                return data_dicts

            if self.cloud == 'private_cloud':
                if self.group_by == 'locations':
                    results = []
                    for model_class in self.platform_type:
                        if model_class in [
                            "ESXi",
                            "OpenStack",
                            "VMware",
                            "United Private Cloud vCenter",
                            "Custom",
                            "vCloud Director",
                            "Proxmox",
                            "G3 KVM",
                            "Hyperv",
                            "Nutanix"
                        ]:
                            data = private_region(self.customer, model_class)
                            results.append(data)

                    if results:
                        flattened_data = [item for sublist in results for item in sublist]
                        merged_data = {}
                        for item in flattened_data:
                            name = item['name']
                            count = item['count']
                            merged_data[name] = merged_data.get(name, 0) + count

                        new_data = [{'name': name, 'count': count} for name, count in merged_data.items()]
                        if new_data:
                            if self.group_by_filter != ["all"]:
                                filter_lower = [name.lower() for name in self.group_by_filter]
                                filtered_data = [data for data in new_data if data['name'].lower() in filter_lower]
                                result = []
                                for data in filtered_data:
                                    result.append(data)
                                return result
                            else:
                                return new_data

                if self.group_by == 'tags':
                    try:
                        data_list = []
                        total = 0
                        for model_class in self.platform_type:
                            if model_class in ["ESXi", "OpenStack", "VMware", "United Private Cloud vCenter", "Custom", "vCloud Director", "Proxmox", "G3 KVM", "Hyperv", "Nutanix"]: 
                                data = private_tags(self.customer, [model_class])
                                if isinstance(data, dict):
                                    data_list.append(data)
                        merged_dict = {}
                        for d in data_list:
                            for key, value in d.items():
                                if key in merged_dict:
                                    merged_dict[key] += value
                                else:
                                    merged_dict[key] = value
                                total += value

                        new_data = [{'name': name, 'count': count} for name, count in merged_dict.items()]
                        if new_data:
                            if self.group_by_filter != ["all"]:
                                filter_lower = [name.lower() for name in self.group_by_filter]
                                filtered_data = [data for data in new_data if data['name'].lower() in filter_lower]
                                result = []
                                for data in filtered_data:
                                    result.append(data)
                                return result
                            else:
                                return new_data
                    except Exception as e:
                        logger.error(e)
                        return []

        if self.widget_type == "metrices":
            time_delta = 0
            if self.period_hour:
                time_delta = self.period_hour * 60
            if self.period_min:
                time_delta += self.period_min
            end_time = datetime.now()
            start_time = end_time - timedelta(minutes=time_delta)
            # Add local timezone
            local_tz = pytz.timezone(settings.TIME_ZONE)
            local_start_time = local_tz.localize(start_time)
            local_end_time = local_tz.localize(end_time)
            # Change to UTC for Zabbix api
            utc_end_time = local_end_time.astimezone(pytz.utc)
            utc_start_time = local_start_time.astimezone(pytz.utc)
            # Changing utc to EPOCH time for Zabbix
            epoch_end_time = calendar.timegm(utc_end_time.timetuple())
            epoch_start_time = calendar.timegm(utc_start_time.timetuple())
            if self.filter_by == "metric":
                if self.device_items:
                    response_data = []
                    for device in self.device_items:
                        host_dict = {}
                        items = device.get('items', [])
                        device_status = device.get('status')
                        item_ids = [item["item_id"] for item in items]
                        host_values = get_items_latest_values(item_ids, self.customer)
                        host_dict["device_name"] = device["name"]
                        host_dict["status"] = device_status
                        host_dict["items"] = host_values
                        response_data.append(host_dict)
                    return response_data
            else:
                if self.filter_by == "top":
                    device_list = None
                elif self.filter_by == "custom":
                    self.top_count = None
                    model_class = Device.get_device_model_name(self.device_type)
                    if model_class:
                        device_list = model_class.objects.filter(uuid__in=self.devices)
                if self.graph_type == "cpu":
                    if self.period == "latest":
                        data = metrice_data_latest(
                            self.customer,
                            device_list=device_list,
                            cpu_flag=True,
                            top_count=self.top_count
                        )
                        if data:
                            transformed_data = []
                            for item in data["top_cpu_usage"]:
                                transformed_data.append({
                                    "host_name": item["host"]["host_name"],
                                    "count": item["lastvalue"],
                                    "name": item["name"],
                                    "unit": item["units"]
                                })
                            return transformed_data
                    elif self.period == "last":
                        period_data = metrice_data_period(
                            self.customer,
                            device_list=device_list,
                            cpu_flag=True,
                            from_time=epoch_start_time,
                            to_time=epoch_end_time,
                            top_count=self.top_count
                        )
                        return period_data if period_data else []
                if self.graph_type == "memory":
                    if self.period == "latest":
                        data = metrice_data_latest(
                            self.customer,
                            device_list=device_list,
                            memory_flag=True,
                            top_count=self.top_count
                        )
                        if data:
                            transformed_data = []
                            for item in data["top_memory_usage"]:
                                transformed_data.append({
                                    "host_name": item["host"]["host_name"],
                                    "count": item["lastvalue"],
                                    "name": item["name"],
                                    "unit": item["units"]
                                })

                            return transformed_data
                        else:
                            return []
                    elif self.period == "last":
                        transformed_data = metrice_data_period(
                            self.customer,
                            device_list=device_list,
                            memory_flag=True,
                            from_time=epoch_start_time,
                            to_time=epoch_end_time,
                            top_count=self.top_count
                        )
                        if transformed_data:
                            return transformed_data

            if self.graph_type == "storage":
                if self.period == "latest":
                    data = metrice_data_latest(
                        self.customer,
                        device_list=device_list,
                        storage_flag=True,
                        top_count=self.top_count
                    )
                    if data:
                        transformed_data = []
                        for item in data["top_storage_usage"]:
                            transformed_data.append({
                                "name": item["host"]["host_name"],
                                "disk": item["name"],
                                "count": item["lastvalue"],
                                "unit": item["units"]
                            })
                        return transformed_data
                elif self.period == "last":
                    transformed_data = metrice_data_period(
                        self.customer,
                        device_list=device_list,
                        storage_flag=True,
                        from_time=epoch_start_time,
                        to_time=epoch_end_time,
                        top_count=self.top_count
                    )
                    if transformed_data:
                        return transformed_data

            if self.graph_type == "network":
                if self.period == "latest":
                    if self.network_group_by == "interfaces":
                        data = metrice_network(self.customer, device_list=device_list)
                        result_data = []
                        final_response_data = []
                        if data:
                            data.sort(key=lambda x: x[self.metrics_network_data]['value'], reverse=True)
                            if self.top_count:
                                data = data[:self.top_count]
                            for item in data:
                                result_data.append({
                                    "interface_name": item["interface_name"],
                                    "device_type": item["host"]["device_type"],
                                    "host": item["host"]["name"],
                                    "receive": item['receive']["converted_value"],
                                    "transmit": item['transmit']['converted_value'],
                                    "bandwidth": str(item['bandwidth']['converted_value']) + ' ' + item['bandwidth']['units'],
                                    "speed": item['speed']['converted_value'],
                                    "inbound_error": item['inbound_error']['value'],
                                    "inbound_discard": item['inbound_discard']['value'],
                                    "outbound_error": item['outbound_error']['value'],
                                    "outbound_discard": item['outbound_discard']['value'],
                                })
                            for item in result_data:
                                new_data_dict = {
                                    "interface_name": item['interface_name'],
                                    "host": item['host'],
                                    "value": item[self.metrics_network_data]
                                }
                                final_response_data.append(new_data_dict)
                        return final_response_data if final_response_data else []
                    elif self.network_group_by == "devices":
                        data = metrice_network_by_group(
                            self.customer,
                            self.view_by,
                            self.metrics_network_data,
                            device_list=device_list,
                            top_count=self.top_count
                        )
                        return data if data else []
                elif self.period == "last":
                    if self.network_group_by == "interfaces":
                        data = metrice_network_period(
                            self.customer,
                            self.metrics_network_data,
                            device_list=device_list,
                            from_time=epoch_start_time,
                            to_time=epoch_end_time,
                            top_count=10
                        )
                        return data if data else []
                    elif self.network_group_by == "devices":
                        data = metrice_network_by_group_period(
                            self.customer, self.view_by,
                            self.metrics_network_data,
                            device_list=device_list,
                            from_time=epoch_start_time,
                            to_time=epoch_end_time,
                            top_count=self.top_count
                        )
                        return data if data else []

        if self.widget_type == 'sustainability':
            if self.group_by == 'device_type':
                name_mapping = {
                    "Switch": "switch",
                    "Firewall": "firewall",
                    "Load Balancer": "load_balancer",
                    "Storage Device": "storage",
                    "BMServer": "baremetal",
                    "Mac Device": "mac_device",
                    "Hypervisors": "hypervisor",
                    "PDU": "pdu",
                    "CustomDevice": "custom"
                }
                data = c02_emission_by_device_type(self, self.customer)
                data_list = [{"name": device_type, "count": round(device_data["co2_emitted"], 2)} for device_type, device_data in data.items()]
                data_list = [entry for entry in data_list if entry['count'] > 0]
                if data_list:
                    if self.group_by_filter != ["all"]:
                        filter_lower = [name_mapping[name] for name in self.group_by_filter if name in name_mapping]
                        filtered_data = [data for data in data_list if data['name'] in filter_lower]
                        return filtered_data
                    else:
                        return data_list

            if self.group_by == 'datacenter':
                data = c02_emission_by_datacenter(self, self.customer)
                transformed_data = []
                for name, info in data.items():
                    transformed_data.append({"name": name, "count": round(info["co2_emitted"], 2)})
                transformed_data = [entry for entry in transformed_data if entry['count'] > 0]
                if transformed_data:
                    if self.group_by_filter != ["all"]:
                        filter_lower = [name.lower() for name in self.group_by_filter]
                        filtered_data = [data for data in transformed_data if data['name'].lower() in filter_lower]
                        result = []
                        for data in filtered_data:
                            result.append(data)
                        return result
                    else:
                        return transformed_data

            if self.group_by == 'tags':
                data = c02_emitted_top_tags(self, self.customer)
                data_list = [{"count": round(device.pop("co2_emitted"), 2), "name": device["name"]} for device in data]
                data_list = [entry for entry in data_list if entry['count'] > 0]
                if data_list:
                    if self.group_by_filter != ["all"]:
                        filter_lower = [name.lower() for name in self.group_by_filter]
                        filtered_data = [data for data in data_list if data['name'].lower() in filter_lower]
                        result = []
                        for data in filtered_data:
                            result.append(data)
                        return result
                    else:
                        return data_list

            if self.group_by == 'cloud_type':
                data = get_combined_co2_data(self, self.customer)
                private_cloud_list = []
                for cloud_name, cloud_data in data.get("private_cloud", {}).items():
                    if isinstance(cloud_data, dict):
                        cloud_info = {"name": cloud_name, "count": round(cloud_data["co2_emitted"], 2)}
                        private_cloud_list.append(cloud_info)
                    else:
                        print("Unexpected data format for cloud_data:", cloud_data)

                aws_info = data.get("aws", {})
                aws_dict = {"name": "aws", "count": round(aws_info.get("aws_total_co2", 0), 2)}

                combined_list = private_cloud_list + [aws_dict]
                combined_list = [entry for entry in combined_list if entry['count'] > 0]
                if combined_list:
                    if self.group_by_filter != ["all"]:
                        filter_lower = [name.lower() for name in self.group_by_filter]
                        filtered_data = [data for data in combined_list if data['name'].lower() in filter_lower]
                        
                        result = []
                        for data in filtered_data:
                            result.append(data)
                        return result
                    else:
                        return combined_list


@receiver(post_save, sender=Widget)
def trigger_sync_task(sender, instance, created, **kwargs):
    from .tasks import sync_task_single_widget_data
    if created:
        sync_task_single_widget_data.delay(instance.customer.id, instance.uuid)
