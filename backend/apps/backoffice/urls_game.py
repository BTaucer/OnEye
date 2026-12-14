from django.urls import path

from apps.backoffice.views.challenges import (
    ChallengeCloseApi,
    ChallengeCreateApi,
    ChallengeDetailApi,
    ChallengeListApi,
    ChallengeOpenApi,
    ChallengeStartVotingApi,
    ChallengeUpdateApi,
    DashboardApi,
)
from apps.backoffice.views.points import UserAdjustPointsApi, UserStatsApi

urlpatterns = [
    path("dashboard/", DashboardApi.as_view(), name="dashboard"),
    path("challenges/", ChallengeListApi.as_view(), name="challenge-list"),
    path("challenges/create/", ChallengeCreateApi.as_view(), name="challenge-create"),
    path("challenges/<int:challenge_id>/", ChallengeDetailApi.as_view(), name="challenge-detail"),
    path("challenges/<int:challenge_id>/update/", ChallengeUpdateApi.as_view(), name="challenge-update"),
    path("challenges/<int:challenge_id>/open/", ChallengeOpenApi.as_view(), name="challenge-open"),
    path("challenges/<int:challenge_id>/start-voting/", ChallengeStartVotingApi.as_view(), name="challenge-start-voting"),
    path("challenges/<int:challenge_id>/close/", ChallengeCloseApi.as_view(), name="challenge-close"),
    path("users/<int:user_id>/adjust-points/", UserAdjustPointsApi.as_view(), name="user-adjust-points"),
    path("users/<int:user_id>/stats/", UserStatsApi.as_view(), name="user-stats"),
]
