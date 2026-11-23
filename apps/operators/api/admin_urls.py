from django.urls import path

from .views import (
    AdminDocumentApproveView,
    AdminDocumentRejectView,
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
    path(
        "<uuid:pk>/documents/<uuid:doc_id>/approve/",
        AdminDocumentApproveView.as_view(),
        name="document-approve",
    ),
    path(
        "<uuid:pk>/documents/<uuid:doc_id>/reject/",
        AdminDocumentRejectView.as_view(),
        name="document-reject",
    ),
]
