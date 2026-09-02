from django.contrib import admin

from .models import Ticket


@admin.register(Ticket)
class TicketAdmin(admin.ModelAdmin):
    list_display = ["ticket_number", "passenger_name", "seat_number", "trip", "status", "used_at"]
    list_filter = ["status"]
    search_fields = ["ticket_number", "passenger_name", "booking__reference"]
    readonly_fields = ["qr_token", "issued_at", "used_at", "checked_in_by"]
