from django.urls import path

from apps.challenges.views import ChallengeOptionsApi, ChallengeSubmitApi

app_name = "challenges"

urlpatterns = [
    path("<int:challenge_id>/options/", ChallengeOptionsApi.as_view(), name="options"),
    path("<int:challenge_id>/submit/", ChallengeSubmitApi.as_view(), name="submit"),
]
