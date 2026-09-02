# 📄 apps/ticketing/api/urls.py   → NEW FILE  (customer + boarding)
from django.urls import path

from .views import TicketDetailView, TicketListView, TicketQRView, TicketValidateView

app_name = "ticketing"

urlpatterns = [
    path("", TicketListView.as_view(), name="list"),
    path("validate/", TicketValidateView.as_view(), name="validate"),
    path("<uuid:pk>/", TicketDetailView.as_view(), name="detail"),
    path("<uuid:pk>/qr.svg", TicketQRView.as_view(), name="qr"),
]
