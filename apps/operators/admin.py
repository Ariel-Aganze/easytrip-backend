from django.contrib import admin

from .models import AgentMembership, Operator, OperatorDocument, PayoutAccount


class OperatorDocumentInline(admin.TabularInline):
    model = OperatorDocument
    extra = 0
    readonly_fields = ["created_at"]


class PayoutAccountInline(admin.TabularInline):
    model = PayoutAccount
    extra = 0
    readonly_fields = ["created_at"]


@admin.register(Operator)
class OperatorAdmin(admin.ModelAdmin):
    list_display = [
        "display_name",
        "operator_type",
        "country",
        "status",
        "submitted_at",
        "verified_at",
    ]
    list_filter = ["status", "operator_type", "country"]
    search_fields = ["display_name", "legal_name", "contact_email", "contact_phone"]
    autocomplete_fields = ["user", "country", "verified_by"]
    readonly_fields = ["created_at", "updated_at", "submitted_at", "verified_at"]
    inlines = [OperatorDocumentInline, PayoutAccountInline]


@admin.register(AgentMembership)
class AgentMembershipAdmin(admin.ModelAdmin):
    list_display = ["user", "operator", "status", "created_at"]
    list_filter = ["status"]
    search_fields = ["user__phone_number", "operator__display_name"]
    autocomplete_fields = ["operator", "user", "created_by"]
