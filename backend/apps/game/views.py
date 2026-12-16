from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.challenges.serializers import SubmissionOutputSerializer
from apps.contents.serializers import ContentPlayerOutputSerializer
from apps.game.selectors import my_result_get, option_list_get, reveal_get, today_get
from apps.game.serializers import MyResultOutputSerializer, RevealOutputSerializer, TodayOutputSerializer
from apps.game.services import pick_submit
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


class ChallengeOptionsApi(APIView):
    permission_classes = [IsConsented]

    def get(self, request, challenge_id: int):
        options = option_list_get(user=request.user, challenge_id=challenge_id)
        return Response(ContentPlayerOutputSerializer(options, many=True).data)


class ChallengeSubmitApi(APIView):
    permission_classes = [IsConsented]

    class InputSerializer(serializers.Serializer):
        content_id = serializers.IntegerField(min_value=1)

    def post(self, request, challenge_id: int):
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        submission = pick_submit(
            user=request.user, challenge_id=challenge_id, content_id=serializer.validated_data["content_id"]
        )
        return Response(SubmissionOutputSerializer(submission).data, status=status.HTTP_201_CREATED)


class MyResultApi(APIView):
    permission_classes = [IsConsented]

    def get(self, request, challenge_id: int):
        return Response(MyResultOutputSerializer(my_result_get(user=request.user, challenge_id=challenge_id)).data)
