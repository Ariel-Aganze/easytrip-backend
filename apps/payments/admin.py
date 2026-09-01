from django.contrib import admin

from .models import Payment, Payout, WebhookEvent


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = [
        "reference",
        "booking",
        "status",
        "amount",
        "currency",
        "network",
        "processed_at",
    ]
    list_filter = ["status", "network", "provider"]
    search_fields = ["reference", "provider_reference", "booking__reference"]
    readonly_fields = ["raw"]


@admin.register(Payout)
class PayoutAdmin(admin.ModelAdmin):
    list_display = [
        "reference",
        "booking",
        "operator",
        "status",
        "amount",
        "currency",
        "attempts",
        "processed_at",
    ]
    list_filter = ["status"]
    search_fields = ["reference", "provider_reference", "booking__reference"]
    readonly_fields = ["raw"]


@admin.register(WebhookEvent)
class WebhookEventAdmin(admin.ModelAdmin):
    list_display = ["provider", "event_id", "kind", "processed", "created_at"]
    list_filter = ["provider", "kind", "processed"]
    search_fields = ["event_id"]
    readonly_fields = ["payload"]
