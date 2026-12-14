from django.urls import path

from apps.juries.views import JuryListApi, JuryReportApi, JuryVoteApi

app_name = "juries"

urlpatterns = [
    path("<int:challenge_id>/jury/", JuryListApi.as_view(), name="list"),
    path("<int:challenge_id>/jury/vote/", JuryVoteApi.as_view(), name="vote"),
    path("<int:challenge_id>/jury/report/", JuryReportApi.as_view(), name="report"),
]
