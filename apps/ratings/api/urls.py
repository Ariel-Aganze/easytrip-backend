from django.urls import path

from .views import ReviewDetailView, ReviewListCreateView

app_name = "ratings"

urlpatterns = [
    path("", ReviewListCreateView.as_view(), name="list-create"),
    path("<uuid:pk>/", ReviewDetailView.as_view(), name="detail"),
]
