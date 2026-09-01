from django.contrib import admin

from .models import Booking, Passenger, SeatOccupancy


class PassengerInline(admin.TabularInline):
    model = Passenger
    extra = 0


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = [
        "reference",
        "trip",
        "customer",
        "status",
        "quantity",
        "ticket_total",
        "currency",
        "created_at",
    ]
    list_filter = ["status", "currency"]
    search_fields = ["reference", "customer__phone_number"]
    readonly_fields = [
        "reference",
        "ticket_total",
        "commission_amount",
        "operator_amount",
        "confirmed_at",
        "cancelled_at",
    ]
    inlines = [PassengerInline]


@admin.register(SeatOccupancy)
class SeatOccupancyAdmin(admin.ModelAdmin):
    list_display = ["trip", "seat_number", "booking"]
    search_fields = ["seat_number", "booking__reference"]
