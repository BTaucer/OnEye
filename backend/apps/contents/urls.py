from django.urls import path

from apps.contents.views import ContentReportApi

app_name = "contents"

urlpatterns = [
    path("<int:content_id>/report/", ContentReportApi.as_view(), name="report"),
]
