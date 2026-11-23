from django.urls import path

from .operator_views import OperatorOwnReviewsView, OperatorRatingSummaryView

app_name = "ratings_operator"

urlpatterns = [
    path("reviews/", OperatorOwnReviewsView.as_view(), name="reviews"),
    path("rating-summary/", OperatorRatingSummaryView.as_view(), name="rating-summary"),
]
