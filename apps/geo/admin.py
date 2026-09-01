from django.contrib import admin

from .models import City, Country, Currency


@admin.register(Currency)
class CurrencyAdmin(admin.ModelAdmin):
    list_display = ["code", "name", "symbol", "decimal_places", "is_active"]
    list_filter = ["is_active"]
    search_fields = ["code", "name"]


@admin.register(Country)
class CountryAdmin(admin.ModelAdmin):
    list_display = [
        "code",
        "name",
        "calling_code",
        "default_currency",
        "default_language",
        "is_active",
    ]
    list_filter = ["is_active", "default_language"]
    search_fields = ["code", "name"]
    autocomplete_fields = ["default_currency"]


@admin.register(City)
class CityAdmin(admin.ModelAdmin):
    list_display = ["name", "country", "is_active"]
    list_filter = ["is_active", "country"]
    search_fields = ["name"]
    autocomplete_fields = ["country"]
