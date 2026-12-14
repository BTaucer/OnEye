from django.urls import path

from apps.analytics.views import ActivityEventCreateApi

app_name = "analytics"

urlpatterns = [
    path("events/", ActivityEventCreateApi.as_view(), name="event-create"),
]
