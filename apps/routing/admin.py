from django.contrib import admin

from .models import Route


@admin.register(Route)
class RouteAdmin(admin.ModelAdmin):
    list_display = ["__str__", "operator", "origin", "destination", "is_active"]
    list_filter = ["is_active", "origin__country"]
    search_fields = ["name", "origin__name", "destination__name"]
    autocomplete_fields = ["operator", "origin", "destination"]
