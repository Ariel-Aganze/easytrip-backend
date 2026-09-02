from django.urls import path

from .views import RefundDetailView, RefundQuoteView, RefundRequestView

app_name = "refunds"

urlpatterns = [
    path("", RefundRequestView.as_view(), name="request"),
    path("quote/", RefundQuoteView.as_view(), name="quote"),
    path("<uuid:pk>/", RefundDetailView.as_view(), name="detail"),
]
