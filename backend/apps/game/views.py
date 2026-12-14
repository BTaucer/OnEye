from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.game.selectors import reveal_get, today_get
from apps.game.serializers import RevealOutputSerializer, TodayOutputSerializer
from apps.scores.selectors import score_history_list
from apps.users.permissions import IsConsented


class TodayApi(APIView):
    permission_classes = [IsConsented]

    def get(self, request):
        today = today_get(user=request.user)
        return Response(TodayOutputSerializer(today, context={"user_id": request.user.pk}).data)


class RevealApi(APIView):
    permission_classes = [IsConsented]

    def get(self, request, challenge_id: int):
        reveal = reveal_get(user=request.user, challenge_id=challenge_id)
        return Response(RevealOutputSerializer(reveal).data)


class HistoryApi(APIView):
    permission_classes = [IsConsented]

    class OutputSerializer(serializers.Serializer):
        id = serializers.IntegerField()
        date = serializers.DateField()
        title = serializers.CharField()
        my_points = serializers.IntegerField()

    def get(self, request):
        return Response(self.OutputSerializer(score_history_list(user=request.user), many=True).data)
