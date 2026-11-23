from django.contrib import admin

from .models import DeviceToken, Notification, NotificationPreference, NotificationTemplate


@admin.register(NotificationTemplate)
class NotificationTemplateAdmin(admin.ModelAdmin):
    list_display = ["event", "channel", "language", "is_active"]
    list_filter = ["event", "channel", "language", "is_active"]


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ["event", "channel", "to_address", "status", "attempts", "sent_at", "created_at"]
    list_filter = ["status", "channel", "event"]
    search_fields = ["to_address", "dedupe_key"]
    readonly_fields = ["metadata"]


@admin.register(NotificationPreference)
class NotificationPreferenceAdmin(admin.ModelAdmin):
    list_display = [
        "user",
        "language",
        "email_enabled",
        "sms_enabled",
        "whatsapp_enabled",
        "push_enabled",
    ]


@admin.register(DeviceToken)
class DeviceTokenAdmin(admin.ModelAdmin):
    list_display = ["user", "platform", "is_active", "last_seen_at"]
    list_filter = ["platform", "is_active"]
    search_fields = ["user__phone_number"]
