from django.db import models

# Create your models here.
from __future__ import unicode_literals

from django.db import models
from app.organization.models import Organization
from app.user2.models import User
from app.Utils.utility import generate_uuid
from cloud.CloudService.models import ColoCloud
from django.contrib.postgres.fields import JSONField, ArrayField
from mtp.models import GroupUserRole
# Create your models here.


class MaintenanceSchedules(models.Model):
    """
    Model Class to store Schdeulers for Maintenance
    """
    INFRA_TYPE_CHOICES = [
        ('All', 'All'),
        ('Custom', 'Custom'),
        ('Filter', 'Filter')
    ]
    SCHEDULE_TYPE_CHOICES = [
        ('One-time', 'One-time'),
        ('Recurring', 'Recurring')
    ]
    RECURRENCE_TYPE_CHOICES = [
        ('Daily', 'Daily'),
        ('Weekly', 'Weekly'),
        ('Monthly', 'Monthly')
    ]
    DAILY_PATTERN_CHOICES = [
        ('Every Weekday', 'Every Weekday'),
        ('Every Custom Day', 'Every Custom Day')
    ]
    MONTHLY_PATTERN_CHOICES = [
        ('Every Month', 'Every Month'),
        ('Every Custom Month Day', 'Every Custom Month Day')
    ]
    MONTH_DAY_TYPE_CHOICES = [
        ('First', 'First'),
        ('Second', 'Second'),
        ('Third', 'Third'),
        ('Fourth', 'Fourth')
    ]
    MONTH_WEEKDAY_TYPE_CHOICES = [
        ('Sunday', 'Sunday'),
        ('Monday', 'Monday'),
        ('Tuesday', 'Tuesday'),
        ('Wednesday', 'Wednesday'),
        ('Thursday', 'Thursday'),
        ('Friday', 'Friday'),
        ('Saturday', 'Saturday')
    ]
    uuid = models.UUIDField(verbose_name='UUID', default=generate_uuid)
    tenant = models.ForeignKey(Organization, null=True, blank=True)
    name = models.CharField(max_length=128, null=True, blank=True)
    description = models.CharField(max_length=1024, verbose_name='Description')
    colo_cloud = models.ForeignKey(ColoCloud, null=True, blank=True)
    infrastructure_type = models.CharField(max_length=128, choices=INFRA_TYPE_CHOICES, null=True, blank=True)
    has_alerts = models.BooleanField(default=False)
    has_notification = models.BooleanField(default=False)
    has_auto_ticketing = models.BooleanField(default=False)
    correlate_all_alerts = models.BooleanField(default=False)
    send_notification = models.BooleanField(default=False)
    send_before_window = models.BooleanField(default=False)
    send_after_window = models.BooleanField(default=False)
    user = models.ManyToManyField(User, null=True, blank=True, related_name='maintenance_schedule_user_field')
    user_group = models.ManyToManyField(GroupUserRole, null=True, blank=True)
    user_and_user_group = ArrayField(models.CharField(max_length=256, null=True, blank=True), null=True, blank=True)
    status = models.CharField(max_length=32, verbose_name='Status', null=True, blank=True)
    maintenance_status = models.BooleanField(default=False)
    timezone = models.CharField(max_length=128, null=True, blank=True)
    schedule_type = models.CharField(max_length=128, choices=SCHEDULE_TYPE_CHOICES, null=True, blank=True)
    start_date = models.DateField(null=True, blank=True)
    recurrence_start_time_hr = models.PositiveIntegerField(default=0, null=True, blank=True)
    recurrence_start_time_min = models.PositiveIntegerField(default=0, null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)
    recurrence_end_time_hr = models.PositiveIntegerField(default=0, null=True, blank=True)
    recurrence_end_time_min = models.PositiveIntegerField(default=0, null=True, blank=True)
    ends_never = models.BooleanField(default=False)
    recurrence_pattern = models.CharField(max_length=128, choices=RECURRENCE_TYPE_CHOICES, null=True, blank=True)
    daily_type = models.CharField(max_length=128, choices=DAILY_PATTERN_CHOICES, null=True, blank=True)
    every_day_count = models.PositiveIntegerField(default=0, null=True, blank=True)
    weekday = ArrayField(models.CharField(max_length=128, null=True, blank=True), null=True, blank=True)
    monthly_type = models.CharField(max_length=128, choices=MONTHLY_PATTERN_CHOICES, null=True, blank=True)
    every_month_count = models.PositiveIntegerField(default=0, null=True, blank=True)
    every_custom_month_day = models.CharField(max_length=128, choices=MONTH_DAY_TYPE_CHOICES, null=True, blank=True)
    every_custom_month_weekday = models.CharField(max_length=128, choices=MONTH_WEEKDAY_TYPE_CHOICES, null=True, blank=True)
    schedule_start_time_hr = models.PositiveIntegerField(default=0, null=True, blank=True)
    schedule_start_time_min = models.PositiveIntegerField(default=0, null=True, blank=True)
    schedule_end_time_hr = models.PositiveIntegerField(default=0, null=True, blank=True)
    schedule_end_time_min = models.PositiveIntegerField(default=0, null=True, blank=True)
    is_delete = models.BooleanField(default=False)
    customer = models.ForeignKey(Organization, null=True, blank=True, related_name='maintenance_schedule_customer')
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.ForeignKey(User, null=True, blank=True, related_name='maintenance_schedule_created_by')
    updated_at = models.DateTimeField(auto_now=True)
    notification_email = JSONField(default=[])
    additional_email = JSONField(default=[])
    alerts_ids = JSONField(default=[])

    def __unicode__(self):
        return self.description

    def __repr__(self):
        return u'%s' % self.description

    @property
    def organization_id(self):
        return self.colo_cloud.customer.id

    class Meta:
        verbose_name = 'Maintenance Schedule'


class Infrastructure(models.Model):
    INFRA_LEVEL_CHOICES = [
        ('Datacenter', 'Datacenter'),
        ('Private Cloud', 'Private Cloud'),
        ('Devices', 'Devices'),
    ]
    uuid = models.UUIDField(default=generate_uuid, unique=True, editable=False)
    maintenance = models.ForeignKey(MaintenanceSchedules, on_delete=models.CASCADE)
    infrastructure_level = models.CharField(max_length=128, choices=INFRA_LEVEL_CHOICES, null=True, blank=True)
    infra_level_types = ArrayField(models.CharField(max_length=128, null=True, blank=True), null=True, blank=True)
    device_list = ArrayField(models.CharField(max_length=2048, null=True, blank=True), null=True, blank=True)
    triggers = ArrayField(models.CharField(max_length=4096, null=True, blank=True), null=True, blank=True)
    filter_rule_meta = JSONField(null=True, blank=True)
    exclude = ArrayField(models.CharField(max_length=128, null=True, blank=True), null=True, blank=True)

    def __str__(self):
        return u'%s' % self.maintenance
