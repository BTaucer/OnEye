from django.urls import path

from apps.backoffice.views.reports import ReportListApi, ReportResolveApi

urlpatterns = [
    path("reports/", ReportListApi.as_view(), name="report-list"),
    path("reports/<int:report_id>/resolve/", ReportResolveApi.as_view(), name="report-resolve"),
]
