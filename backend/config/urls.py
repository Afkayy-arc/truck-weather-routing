from django.urls import path
from planner.views import GeocodeView, PlanView, health

urlpatterns = [
    path("api/health", health),
    path("api/geocode", GeocodeView.as_view()),
    path("api/plan", PlanView.as_view()),
]
