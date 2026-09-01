from django.contrib import admin

from .models import Trip


@admin.register(Trip)
class TripAdmin(admin.ModelAdmin):
    list_display = [
        "__str__",
        "operator",
        "vehicle",
        "departure_datetime",
        "price",
        "currency",
        "status",
        "total_seats",
        "seats_booked",
    ]
    list_filter = ["status", "currency", "operator"]
    search_fields = [
        "route__origin__name",
        "route__destination__name",
        "vehicle__registration_number",
    ]
    autocomplete_fields = ["operator", "route", "vehicle"]
    readonly_fields = ["total_seats", "seats_booked", "published_at", "created_at", "updated_at"]
