from django.contrib import admin

from .models import Seat, Vehicle, VehicleType


@admin.register(VehicleType)
class VehicleTypeAdmin(admin.ModelAdmin):
    list_display = ["code", "name", "is_active"]
    search_fields = ["code", "name"]


class SeatInline(admin.TabularInline):
    model = Seat
    extra = 0


@admin.register(Vehicle)
class VehicleAdmin(admin.ModelAdmin):
    list_display = [
        "registration_number",
        "brand",
        "model_name",
        "vehicle_type",
        "operator",
        "capacity",
        "status",
        "is_verified",
    ]
    list_filter = ["status", "is_verified", "vehicle_type"]
    search_fields = ["registration_number", "brand", "model_name"]
    autocomplete_fields = ["operator", "vehicle_type"]
    inlines = [SeatInline]
