from django.urls import path

from apps.backoffice.views.analytics import AnalyticsExportApi, AnalyticsOverviewApi

urlpatterns = [
    path("analytics/", AnalyticsOverviewApi.as_view(), name="analytics"),
    path("analytics/export/", AnalyticsExportApi.as_view(), name="analytics-export"),
]
