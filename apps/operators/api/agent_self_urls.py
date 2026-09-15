from django.urls import path

from .views import MyOperatorsView

app_name = "agent"

urlpatterns = [path("operators/", MyOperatorsView.as_view(), name="operators")]
