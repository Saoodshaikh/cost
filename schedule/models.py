from django.db import models
import uuid
from users.models import Organisation, User


class OperationDelay(models.Model):
    uuid = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    customer = models.ForeignKey(Organisation, on_delete=models.CASCADE, related_name='operation_delays')
    vehicle = models.CharField(max_length=255, null=False, blank=False)
    shift = models.CharField(max_length=255, null=False, blank=False)
    reason = models.TextField(null=True, blank=True)
    delay_duration = models.PositiveIntegerField(help_text="Delay duration in minutes", null=True, blank=True)
    reported_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='reported_delays')
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Operation Delay'
        verbose_name_plural = 'Operation Delays'
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.vehicle} - {self.shift}"
