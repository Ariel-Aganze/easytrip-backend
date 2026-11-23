from django.urls import path

from .views import AdminRefundListView, AdminRefundRetryView

app_name = "refunds_admin"

urlpatterns = [
    path("", AdminRefundListView.as_view(), name="list"),
    path("<uuid:pk>/retry/", AdminRefundRetryView.as_view(), name="retry"),
]
