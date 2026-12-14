from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.contents.services import report_create
from apps.users.permissions import IsConsented


class ContentReportApi(APIView):
    permission_classes = [IsConsented]

    class InputSerializer(serializers.Serializer):
        reason = serializers.CharField(max_length=500)
        challenge_id = serializers.IntegerField(required=False, allow_null=True, min_value=1)

    def post(self, request, content_id: int):
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        report = report_create(user=request.user, content_id=content_id, **serializer.validated_data)
        return Response({"id": report.pk}, status=status.HTTP_201_CREATED)
