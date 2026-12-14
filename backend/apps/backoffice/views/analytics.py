import csv
from collections.abc import Iterable, Iterator
from datetime import date, datetime

from django.http import StreamingHttpResponse
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.analytics.selectors import EXPORT_TABLES, analytics_export_get, analytics_overview_get
from apps.backoffice.permissions import IsStaff


class _FilterSerializer(serializers.Serializer):
    challenge_id = serializers.IntegerField(required=False, min_value=1)


class AnalyticsOverviewApi(APIView):
    permission_classes = [IsStaff]

    def get(self, request):
        filters = _FilterSerializer(data=request.query_params)
        filters.is_valid(raise_exception=True)
        return Response(analytics_overview_get(user=request.user, filters=filters.validated_data))


class _Echo:
    def write(self, value: str) -> str:
        return value


def _cell(value) -> str:
    if value is None:
        return ""
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return str(value)


def _csv_lines(columns: list[str], rows: Iterable) -> Iterator[str]:
    writer = csv.writer(_Echo())
    yield writer.writerow(columns)
    for row in rows:
        yield writer.writerow([_cell(v) for v in row])


class AnalyticsExportApi(APIView):
    permission_classes = [IsStaff]

    class FilterSerializer(_FilterSerializer):
        table = serializers.ChoiceField(choices=EXPORT_TABLES)

    def get(self, request):
        filters = self.FilterSerializer(data=request.query_params)
        filters.is_valid(raise_exception=True)
        data = dict(filters.validated_data)
        table = data.pop("table")
        columns, rows = analytics_export_get(user=request.user, table=table, filters=data)
        response = StreamingHttpResponse(_csv_lines(columns, rows), content_type="text/csv")
        response["Content-Disposition"] = f'attachment; filename="oneye-{table}.csv"'
        return response
