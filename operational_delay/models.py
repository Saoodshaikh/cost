import uuid
from django.db import models
from users.models import Organisation


class OperationalDelay(models.Model):
    DELAY_STATUS_CHOICES = (
        ('open', 'Open'),
        ('in_progress', 'In Progress'),
        ('resolved', 'Resolved'),
        ('closed', 'Closed'),
    )

    uuid = models.UUIDField(default=uuid.uuid4, unique=True)
    customer = models.ForeignKey(
        Organisation, on_delete=models.CASCADE, null=False, blank=False, db_index=True
    )
    title = models.CharField(max_length=255)
    description = models.TextField(max_length=2000, blank=True, default='')
    delay_reason = models.CharField(max_length=255, blank=True, default='')
    delay_duration_minutes = models.PositiveIntegerField(default=0)
    vehicle = models.CharField(max_length=255, null=True, blank=True)
    shift = models.CharField(max_length=255, null=True, blank=True)
    shift_id = models.CharField(max_length=255, null=True, blank=True)
    status = models.CharField(
        max_length=20, choices=DELAY_STATUS_CHOICES, default='open', db_index=True
    )
    reported_at = models.DateTimeField(null=True, blank=True)
    resolved_at = models.DateTimeField(null=True, blank=True)
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Operational Delay'
        verbose_name_plural = 'Operational Delays'

    def __str__(self):
        return f"{self.title} - {self.status}"
