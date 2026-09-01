from django.contrib import admin

from .models import CommissionRule


@admin.register(CommissionRule)
class CommissionRuleAdmin(admin.ModelAdmin):
    list_display = [
        "scope_type",
        "percentage",
        "country",
        "vehicle_type",
        "operator",
        "route",
        "is_active",
    ]
    list_filter = ["scope_type", "is_active"]
    autocomplete_fields = ["country", "vehicle_type", "operator", "route"]
