from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.backoffice.permissions import IsStaff
from apps.contents.models import Report
from apps.contents.selectors import report_list
from apps.contents.services import report_resolve


class ReportOutputSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    content_id = serializers.IntegerField()
    content_image_url = serializers.SerializerMethodField()
    user_nickname = serializers.CharField(source="user.nickname")
    challenge_id = serializers.IntegerField(allow_null=True)
    reason = serializers.CharField()
    status = serializers.CharField()
    created_at = serializers.DateTimeField()

    def get_content_image_url(self, report) -> str:
        return report.content.image.url


class ReportListApi(APIView):
    permission_classes = [IsStaff]

    class FilterSerializer(serializers.Serializer):
        status = serializers.ChoiceField(choices=Report.Status.choices, required=False)

    def get(self, request):
        filters = self.FilterSerializer(data=request.query_params)
        filters.is_valid(raise_exception=True)
        reports = report_list(user=request.user, filters=filters.validated_data)
        return Response(ReportOutputSerializer(reports, many=True).data)


class ReportResolveApi(APIView):
    permission_classes = [IsStaff]

    class InputSerializer(serializers.Serializer):
        remove_content = serializers.BooleanField(required=False, default=False)

    def post(self, request, report_id: int):
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        report = report_resolve(user=request.user, report_id=report_id, **serializer.validated_data)
        return Response(ReportOutputSerializer(report).data)
