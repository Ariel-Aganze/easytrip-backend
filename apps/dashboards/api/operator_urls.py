from django.urls import path

from .views import OperatorDashboardView

app_name = "dashboards_operator"

urlpatterns = [path("dashboard/", OperatorDashboardView.as_view(), name="dashboard")]
