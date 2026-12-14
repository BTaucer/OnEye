from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.backoffice.permissions import IsStaff
from apps.scores.selectors import score_user_stats_get
from apps.scores.services import score_adjust


class UserAdjustPointsApi(APIView):
    permission_classes = [IsStaff]

    class InputSerializer(serializers.Serializer):
        challenge_id = serializers.IntegerField(min_value=1)
        points = serializers.IntegerField()
        reason = serializers.CharField(max_length=500)

    def post(self, request, user_id: int):
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        entry = score_adjust(user=request.user, user_id=user_id, **serializer.validated_data)
        stats = score_user_stats_get(user=request.user, user_id=user_id)
        return Response({"id": entry.id, **stats}, status=status.HTTP_201_CREATED)


class UserStatsApi(APIView):
    permission_classes = [IsStaff]

    def get(self, request, user_id: int):
        return Response(score_user_stats_get(user=request.user, user_id=user_id))
