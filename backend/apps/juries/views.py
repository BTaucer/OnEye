from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.juries.models import Vote
from apps.juries.selectors import jury_item_list_for_player, jury_progress_get
from apps.juries.services import jury_item_report, vote_create
from apps.users.permissions import IsConsented


class JuryItemOutputSerializer(serializers.Serializer):
    """No content id and no origin: only what a player needs to judge the image."""

    item_id = serializers.IntegerField(source="id")
    image_url = serializers.SerializerMethodField()
    my_vote = serializers.CharField(allow_null=True)

    def get_image_url(self, item) -> str:
        return item.content.image.url


class JuryListApi(APIView):
    permission_classes = [IsConsented]

    def get(self, request, challenge_id: int):
        items = jury_item_list_for_player(user=request.user, challenge_id=challenge_id)
        data = JuryItemOutputSerializer(items, many=True).data
        progress = jury_progress_get(user=request.user, challenge_id=challenge_id)
        return Response({"items": data, "voted": progress["voted"], "total": progress["total"]})


class JuryVoteApi(APIView):
    permission_classes = [IsConsented]

    class InputSerializer(serializers.Serializer):
        item_id = serializers.IntegerField(min_value=1)
        decision = serializers.ChoiceField(choices=Vote.Decision.values)
        confidence = serializers.IntegerField(required=False, allow_null=True, min_value=1, max_value=3)

    def post(self, request, challenge_id: int):
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        vote = vote_create(user=request.user, challenge_id=challenge_id, **serializer.validated_data)
        return Response({"item_id": vote.item_id, "decision": vote.decision}, status=status.HTTP_201_CREATED)


class JuryReportApi(APIView):
    permission_classes = [IsConsented]

    class InputSerializer(serializers.Serializer):
        item_id = serializers.IntegerField(min_value=1)
        reason = serializers.CharField(max_length=500)

    def post(self, request, challenge_id: int):
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        jury_item_report(user=request.user, challenge_id=challenge_id, **serializer.validated_data)
        return Response(status=status.HTTP_201_CREATED)
