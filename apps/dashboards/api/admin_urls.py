from django.urls import path

from .views import AdminDashboardView

app_name = "dashboards_admin"

urlpatterns = [path("dashboard/", AdminDashboardView.as_view(), name="dashboard")]
