from django.contrib import admin

from .models import OperatorLedgerEntry, Payment, Payout, WebhookEvent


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
        "gross_amount",
        "deducted_amount",
        "amount",
        "currency",
        "release_after",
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


@admin.register(OperatorLedgerEntry)
class OperatorLedgerEntryAdmin(admin.ModelAdmin):
    list_display = ["created_at", "operator", "kind", "amount", "currency", "booking", "payout"]
    list_filter = ["kind", "currency"]
    search_fields = ["operator__display_name", "booking__reference", "payout__reference"]
    readonly_fields = [f.name for f in OperatorLedgerEntry._meta.fields]
