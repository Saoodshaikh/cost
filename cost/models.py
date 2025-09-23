from django.db import models
import uuid
from users.models import Organisation
from django.core.exceptions import ValidationError

class CostModel(models.Model):
    PLAN_TYPE_CHOICES = (
        ('All At One Price', 'All at one Price'),
        ('CPU Only', 'CPU Only'),
        ('Memory Only', 'Memory Only'),
        ('Disk Only', 'Disk Only'),
        ('CPU and Memory', 'CPU and Memory')
    )

    PRICE_UNIT_CHOICES = (
        ('Minutes', 'Minutes'),
        ('Hourly', 'Hourly'),
        ('Daily', 'Daily'),
        ('Monthly', 'Monthly'),
        ('Yearly', 'Yearly'),
        ('2 Year', '2 Year'),
        ('3 Year', '3 Year')
    )

    ALLOCATION_CHOICES = (
        ('Always', 'Always'),
        ('Running Only', 'Running Only')
    )

    REGION_CHOICES = (
        ('mumbai maharastra', 'mumbai maharastra'),
        ('Bangluru MIDC', 'Bangluru MIDC'),
        ('San Francisco', 'San Francisco')
    )

    DATACENTER_CHOICES = (
        ('Test DC', 'Test DC'),
        ('DC1', 'DC1')
    )

    plan_mapping_uuid = models.UUIDField(default=uuid.uuid4)
    uuid = models.UUIDField(default=uuid.uuid4, unique=True)
    customer = models.ForeignKey(Organisation, on_delete=models.CASCADE, null=False, blank=False)
    plan_name = models.CharField(max_length=100)
    plan_description = models.TextField(max_length=2000)
    plan_type = models.CharField(choices=PLAN_TYPE_CHOICES, max_length=30, db_index=True)
    price_unit = models.CharField(choices=PRICE_UNIT_CHOICES, max_length=30, db_index=True)
    price_allocation = models.CharField(choices=ALLOCATION_CHOICES, max_length=30, db_index=True)
    unit_cost = models.FloatField()
    disk_type = models.CharField(max_length=20, default='SSD', blank=True)
    regions = models.CharField(choices=REGION_CHOICES, blank=True)
    datacenter = models.CharField(choices=DATACENTER_CHOICES, blank=True)
    is_active = models.BooleanField(default=True, db_index=True)
    is_master = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now_add=True)

    @property
    def organisation_id(self):
        return self.customer.id
    

    
    def __str__(self):
        return self.plan_name
    
    def save(self, *args, **kwargs):
        self.plan_name = self.plan_name.title()

        if CostModel.objects.filter(customer=self.customer, plan_name=self.plan_name, regions=self.regions, is_master=True).exclude(
            plan_mapping_uuid=self.plan_mapping_uuid, uuid=self.uuid).exists():
            raise ValidationError("Cost plan with this plan name already exists")
        
        if CostModel.objects.filter(customer=self.customer, plan_type=self.plan_type, regions=self.regions,
                                           price_unit=self.price_unit, price_allocation=self.price_allocation, disk_type=self.disk_type,
                                           is_master=True).exclude(plan_mapping_uuid=self.plan_mapping_uuid).exists():
            raise ValidationError("A cost plan with this plan type, price unit and allocation are already exists")
        
        super(CostModel, self).save(*args, **kwargs)

    