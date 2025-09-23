from django.db import models
import uuid
from cost.models import Organisation
from django.core.exceptions import ValidationError
from cost.models  import CostModel

CLOUD_CHOICES = (
        ('Custom', 'Custom'),
        ('Hyperv', 'Hyperv'),
        ('Nutanix', 'Nutanix'),
        ('United Private Cloud', 'United Private Cloud'),
        ('vCloud Director', 'Vcloud Director'),
        ('Vmware', 'Vmware')
    )

class ResourceModel(models.Model):
    DISK_TYPE_CHOICES = (
        ('HDD', 'HDD'),
        ('SSD', 'SSD')
    )

    PLAN_TYPE = (
        ('ALL AT ONE PRICE', 'All At One Price'),
        ('RESOURCE MODEL', 'Resource Model')
    )

    PRICE_UNIT = (
        ('Minute', 'Minute'),
        ('Hourly', 'Hourly'),
        ('Daily', 'Daily'),
        ('Monthly', 'Monthly'),
        ('Yearly', 'Yearly'),
        ('2 Year', '2 Year'),
        ('3 Year', '3 Year'),
        ('5 Year', '5 Year'),
        ('10 Year', '10 Year')
    )

    resource_mapping_uuid = models.UUIDField(default=uuid.uuid4)
    uuid = models.UUIDField(default=uuid.uuid4, unique=True)
    customer = models.ForeignKey(Organisation, on_delete=models.CASCADE, null=False, blank=False, db_index=True)
    resource_name = models.CharField(max_length=255, null=True, blank=True)
    resource_description = models.CharField(max_length=500, null=True, blank=True)
    cloud_type = models.CharField(max_length=255, null=True, blank=True, choices=CLOUD_CHOICES)
    cpu_size = models.IntegerField(default=1, db_index=True)
    cpu_customization = models.BooleanField(default=False)
    memory_size = models.IntegerField(default=1, db_index=True)
    memory_unity = models.CharField(max_length=10, default='GB')
    memory_customization = models.BooleanField(default=False)
    storage_size = models.IntegerField(default=1, db_index=True)
    storage_unity = models.CharField(max_length=10, default='GB')
    storage_customization = models.BooleanField(default=False)
    disk_type = models.CharField(choices=DISK_TYPE_CHOICES, default='SSD', blank=True)
    allow_multiple_disk = models.BooleanField(default=False)
    plan_type = models.CharField(choices=PLAN_TYPE, db_index=True)
    price_unit = models.CharField(max_length=30, choices=PRICE_UNIT, db_index=True)
    price_cost = models.IntegerField()
    region = models.JSONField(default=list)
    datacenter = models.JSONField(default=list)
    is_active = models.BooleanField(default=True, db_index=True)
    lock_plan = models.BooleanField(default=False)
    is_master = models.BooleanField(default=False)

    @property
    def organization_id(self):
        return self.customer.id
    
    def __str__(self):
        return self.resource_name
    
    def save(self, *args, **kwargs):
        self.resource_name = self.resource_name.lower()
        self.price_unit = self.price_unit.upper()

        if ResourceModel.objects.filter(customer=self.customer, cloud_type=self.cloud_type, resource_name=self.resource_name, is_master=True,
                                        region_contain =self.region).exclude(resource_mapping_uuid=self.resource_mapping_uuid).exists():
            raise ValidationError("A Resource plan with resource name is already exitst")
        
        if ResourceModel.objects.filter(customer=self.customer, cpu_size=self.cpu_size, cpu_customization=self.cpu_customization,
                                           memory_size=self.memory_size, memory_customization=self.memory_customization,
                                           cloud_type=self.cloud_type, storage_size=self.storage_size, storage_unit=self.storage_unit,
                                           storage_customization=self.storage_customization, cost_type=self.cost_type,
                                           allow_multiple_disk=self.allow_multiple_disk, regions__contains=self.regions, disk_type=self.disk_type,
                                           is_master=True).exclude(plan_mapping_uuid=self.plan_mapping_uuid).exists():
            raise ValidationError("A resource plan with the given system configuration is already exists.")
        super(ResourceModel, self).save(*args, **kwargs)


class ResourceCostModel(models.Model):
    uuid = models.UUIDField(unique=True, default=uuid.uuid4)
    resource_plan = models.ForeignKey(ResourceModel, on_delete=models.CASCADE)
    cost_plan = models.ForeignKey(CostModel, on_delete=models.CASCADE)
    is_active = models.BooleanField(default=True, db_index=True)
    removed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        verbose_name = 'Resource Plan Costs'
        ordering = ['created_at']





    





    
