from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.scores.selectors import (
    score_daily_board_get,
    score_leaderboard_list,
    score_month_get,
    score_my_stats_get,
)
from apps.users.permissions import IsConsented


class LeaderboardApi(APIView):
    """Monthly leaderboard (statistics limited to that month)."""

    permission_classes = [IsConsented]

    class RowSerializer(serializers.Serializer):
        rank = serializers.IntegerField()
        nickname = serializers.CharField()
        points = serializers.IntegerField()
        challenges_played = serializers.IntegerField()
        jury_accuracy = serializers.FloatField(allow_null=True)
        fooled_count = serializers.IntegerField()
        is_me = serializers.SerializerMethodField()

        def get_is_me(self, row) -> bool:
            return row.pk == self.context["user_id"]

    def get(self, request):
        month = score_month_get()
        rows = self.RowSerializer(score_leaderboard_list(month=month), many=True, context={"user_id": request.user.pk})
        return Response({"month": month["key"], "is_previous_month": month["is_previous_month"], "rows": rows.data})


class DailyLeaderboardApi(APIView):
    """Live board of the open round; rows only once enough players have finished."""

    permission_classes = [IsConsented]

    class RowSerializer(serializers.Serializer):
        rank = serializers.IntegerField()
        nickname = serializers.CharField()
        points = serializers.IntegerField()
        is_me = serializers.BooleanField()

    def get(self, request):
        board = score_daily_board_get(user_id=request.user.pk)
        return Response({**board, "rows": self.RowSerializer(board["rows"], many=True).data})


class MyScoreApi(APIView):
    permission_classes = [IsConsented]

    def get(self, request):
        return Response(score_my_stats_get(user=request.user, month=score_month_get()))
