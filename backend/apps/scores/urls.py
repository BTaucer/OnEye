from django.urls import path

from apps.scores.views import LeaderboardApi, MyScoreApi

app_name = "scores"

urlpatterns = [
    path("leaderboard/", LeaderboardApi.as_view(), name="leaderboard"),
    path("me/", MyScoreApi.as_view(), name="me"),
]
