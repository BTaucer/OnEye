from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.challenges.selectors import challenge_get, challenge_option_list
from apps.challenges.serializers import SubmissionOutputSerializer
from apps.challenges.services import submission_create
from apps.contents.serializers import ContentPlayerOutputSerializer
from apps.core.exceptions import ApplicationError
from apps.users.permissions import IsConsented


class ChallengeOptionsApi(APIView):
    permission_classes = [IsConsented]

    def get(self, request, challenge_id: int):
        challenge = challenge_get(user=request.user, challenge_id=challenge_id)
        if challenge.status != "selection":
            raise ApplicationError("Odabir slike trenutno nije otvoren.")
        options = challenge_option_list(user=request.user, challenge_id=challenge.id)
        return Response(ContentPlayerOutputSerializer(options, many=True).data)


class ChallengeSubmitApi(APIView):
    permission_classes = [IsConsented]

    class InputSerializer(serializers.Serializer):
        content_id = serializers.IntegerField(min_value=1)

    def post(self, request, challenge_id: int):
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        submission = submission_create(
            user=request.user, challenge_id=challenge_id, content_id=serializer.validated_data["content_id"]
        )
        return Response(SubmissionOutputSerializer(submission).data, status=status.HTTP_201_CREATED)
