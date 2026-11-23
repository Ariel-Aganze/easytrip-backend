from django.urls import path

from .views import AuditLogListView

app_name = "audit_admin"

urlpatterns = [path("audit-log/", AuditLogListView.as_view(), name="list")]
