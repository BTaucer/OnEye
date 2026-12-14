from django.urls import path

from apps.game.views import TodayApi

app_name = "game"

urlpatterns = [
    path("today/", TodayApi.as_view(), name="today"),
]
