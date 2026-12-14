from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.scores.selectors import score_leaderboard_list, score_my_stats_get
from apps.users.permissions import IsConsented


class LeaderboardApi(APIView):
    permission_classes = [IsConsented]

    class OutputSerializer(serializers.Serializer):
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
        serializer = self.OutputSerializer(
            score_leaderboard_list(), many=True, context={"user_id": request.user.pk}
        )
        return Response(serializer.data)


class MyScoreApi(APIView):
    permission_classes = [IsConsented]

    def get(self, request):
        return Response(score_my_stats_get(user=request.user))
