from django.urls import path

from apps.game.views import HistoryApi, RevealApi

# Mounted under /api/challenges/ next to the challenges and juries urls.
urlpatterns = [
    path("history/", HistoryApi.as_view(), name="history"),
    path("<int:challenge_id>/reveal/", RevealApi.as_view(), name="reveal"),
]
