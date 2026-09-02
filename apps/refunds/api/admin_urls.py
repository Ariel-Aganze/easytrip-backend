from django.urls import path

from .views import AdminRefundListView

app_name = "refunds_admin"

urlpatterns = [path("", AdminRefundListView.as_view(), name="list")]
