from django.contrib import admin

from .models import OperatorRating, Review


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ["operator", "overall_rating", "customer", "trip", "is_published", "created_at"]
    list_filter = ["is_published", "overall_rating"]
    search_fields = ["operator__display_name", "booking__reference"]


@admin.register(OperatorRating)
class OperatorRatingAdmin(admin.ModelAdmin):
    list_display = ["operator", "average", "count"]
    search_fields = ["operator__display_name"]
