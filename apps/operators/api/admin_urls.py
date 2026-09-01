from django.urls import path

from .views import (
    AdminOperatorApproveView,
    AdminOperatorDetailView,
    AdminOperatorListView,
    AdminOperatorReactivateView,
    AdminOperatorRejectView,
    AdminOperatorSuspendView,
)

app_name = "operators_admin"

urlpatterns = [
    path("", AdminOperatorListView.as_view(), name="list"),
    path("<uuid:pk>/", AdminOperatorDetailView.as_view(), name="detail"),
    path("<uuid:pk>/approve/", AdminOperatorApproveView.as_view(), name="approve"),
    path("<uuid:pk>/reject/", AdminOperatorRejectView.as_view(), name="reject"),
    path("<uuid:pk>/suspend/", AdminOperatorSuspendView.as_view(), name="suspend"),
    path("<uuid:pk>/reactivate/", AdminOperatorReactivateView.as_view(), name="reactivate"),
]
