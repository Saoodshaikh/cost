from django.contrib import admin
from .models import OperationalDelay


@admin.register(OperationalDelay)
class OperationalDelayAdmin(admin.ModelAdmin):
    list_display = ['title', 'customer', 'vehicle', 'shift', 'status', 'created_at']
    list_filter = ['status', 'is_active']
    search_fields = ['title', 'vehicle', 'shift', 'delay_reason']
    readonly_fields = ['uuid', 'created_at', 'updated_at']
