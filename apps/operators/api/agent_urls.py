from django.urls import path

from .views import AgentListCreateView, AgentRevokeView

app_name = "operators_agents"

urlpatterns = [
    path("", AgentListCreateView.as_view(), name="list-create"),
    path("<uuid:pk>/revoke/", AgentRevokeView.as_view(), name="revoke"),
]
