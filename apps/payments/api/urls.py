from django.urls import path

from .views import PaymentDetailView, PaymentInitiateView, PaymentWebhookView

app_name = "payments"

urlpatterns = [
    path("", PaymentInitiateView.as_view(), name="initiate"),
    path("webhooks/<str:provider>/", PaymentWebhookView.as_view(), name="webhook"),
    path("<uuid:pk>/", PaymentDetailView.as_view(), name="detail"),
]
