from django.urls import path

from .views import OperatorReviewsView

app_name = "ratings_public"

urlpatterns = [
    path("<uuid:operator_id>/reviews/", OperatorReviewsView.as_view(), name="operator-reviews"),
]
