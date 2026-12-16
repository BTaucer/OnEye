from django.urls import path

from apps.scores.views import DailyLeaderboardApi, LeaderboardApi, MyScoreApi

app_name = "scores"

urlpatterns = [
    path("leaderboard/", LeaderboardApi.as_view(), name="leaderboard"),
    path("leaderboard/today/", DailyLeaderboardApi.as_view(), name="leaderboard-today"),
    path("me/", MyScoreApi.as_view(), name="me"),
]
