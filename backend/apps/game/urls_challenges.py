from django.urls import path

from apps.game.views import ChallengeOptionsApi, ChallengeSubmitApi, HistoryApi, MyResultApi, RevealApi

# Mounted under /api/challenges/ next to the juries urls.
urlpatterns = [
    path("history/", HistoryApi.as_view(), name="history"),
    path("<int:challenge_id>/options/", ChallengeOptionsApi.as_view(), name="options"),
    path("<int:challenge_id>/submit/", ChallengeSubmitApi.as_view(), name="submit"),
    path("<int:challenge_id>/my-result/", MyResultApi.as_view(), name="my-result"),
    path("<int:challenge_id>/reveal/", RevealApi.as_view(), name="reveal"),
]
