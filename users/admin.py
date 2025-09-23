from django.contrib import admin
from .models import Organisation, User
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

@admin.register(Organisation)
class OrgAdmin(admin.ModelAdmin):
    list_display = ['id', 'name', 'created_at']
    search_fields = ['name']

class UserAdmin(BaseUserAdmin):
    model = User
    list_display = ["id", "email", "first_name", "last_name", "role", "org", "is_active", "is_staff"]
    list_filter = ["role", "org", "is_active"]
    search_fields = ["email", "first_name", "last_name"]
    ordering = ['email']
    fieldsets = (
        (None, {"fields": ("email", "password")}),
        ("Personal Info", {"fields": ("first_name", "last_name", "phone_number", "address")}),
        ("Permissions", {"fields": ("role", "org", "is_active", "is_staff", "is_superuser")}),
        ("Important Dates", {"fields": ("last_login", "date_joined")}),
    )

    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": ("email", "first_name", "last_name", "password1", "password2", "role", "org"),
            },
        ),
    )


admin.site.register(User, UserAdmin)

