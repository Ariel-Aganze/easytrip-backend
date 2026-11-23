from django.contrib import admin

from .models import CancellationPolicy, CancellationTier, Refund


class CancellationTierInline(admin.TabularInline):
    model = CancellationTier
    extra = 0


@admin.register(CancellationPolicy)
class CancellationPolicyAdmin(admin.ModelAdmin):
    list_display = ["name", "operator", "is_active"]
    list_filter = ["is_active"]
    autocomplete_fields = ["operator"]
    inlines = [CancellationTierInline]


@admin.register(Refund)
class RefundAdmin(admin.ModelAdmin):
    list_display = [
        "reference",
        "booking",
        "kind",
        "status",
        "refund_percentage",
        "refund_amount",
        "currency",
        "processed_at",
    ]
    list_filter = ["status"]
    search_fields = ["reference", "booking__reference"]
    readonly_fields = ["raw"]
