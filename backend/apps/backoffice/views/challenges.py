from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.backoffice.permissions import IsStaff
from apps.challenges.services import challenge_create, challenge_update
from apps.game.selectors import challenge_backoffice_get, dashboard_get
from apps.game.services import round_close, round_open, round_start_voting
from apps.juries.selectors import challenge_stats_list


class ChallengeInputSerializer(serializers.Serializer):
    date = serializers.DateField()
    title = serializers.CharField(max_length=200)
    ai_option_ids = serializers.ListField(child=serializers.IntegerField(min_value=1), required=False)
    real_content_ids = serializers.ListField(child=serializers.IntegerField(min_value=1), required=False)
    selection_starts_at = serializers.DateTimeField()
    selection_ends_at = serializers.DateTimeField()
    voting_ends_at = serializers.DateTimeField()
    jury_size = serializers.IntegerField(min_value=1, required=False, allow_null=True, default=None)


class ChallengeListItemSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    date = serializers.DateField()
    title = serializers.CharField()
    status = serializers.CharField()
    selection_starts_at = serializers.DateTimeField()
    selection_ends_at = serializers.DateTimeField()
    voting_ends_at = serializers.DateTimeField()
    submissions = serializers.IntegerField(source="submissions_count")
    jurors = serializers.IntegerField(source="jurors_count")
    votes = serializers.IntegerField(source="votes_count")


class JurorSerializer(serializers.Serializer):
    nickname = serializers.CharField(source="user.nickname")
    voted = serializers.IntegerField()
    total = serializers.IntegerField()


class ItemSerializer(serializers.Serializer):
    item_id = serializers.IntegerField(source="id")
    content_id = serializers.IntegerField()
    image_url = serializers.SerializerMethodField()
    origin = serializers.CharField(source="content.origin")
    position = serializers.IntegerField()
    decision = serializers.CharField()
    accept_count = serializers.IntegerField()
    reject_count = serializers.IntegerField()
    submitted_by_count = serializers.IntegerField()

    def get_image_url(self, item) -> str:
        return item.content.image.url


class ChallengeDetailSerializer(serializers.Serializer):
    id = serializers.IntegerField(source="challenge.id")
    date = serializers.DateField(source="challenge.date")
    title = serializers.CharField(source="challenge.title")
    status = serializers.CharField(source="challenge.status")
    selection_starts_at = serializers.DateTimeField(source="challenge.selection_starts_at")
    selection_ends_at = serializers.DateTimeField(source="challenge.selection_ends_at")
    voting_ends_at = serializers.DateTimeField(source="challenge.voting_ends_at")
    jury_size = serializers.IntegerField(source="challenge.jury_size", allow_null=True)
    ai_option_ids = serializers.ListField(child=serializers.IntegerField())
    real_content_ids = serializers.ListField(child=serializers.IntegerField())
    submissions = serializers.IntegerField()
    jurors = JurorSerializer(many=True)
    items = ItemSerializer(many=True)


def _detail_response(*, user, challenge_id: int, status_code: int = status.HTTP_200_OK) -> Response:
    detail = challenge_backoffice_get(user=user, challenge_id=challenge_id)
    return Response(ChallengeDetailSerializer(detail).data, status=status_code)


class DashboardApi(APIView):
    permission_classes = [IsStaff]

    def get(self, request):
        return Response(dashboard_get(user=request.user))


class ChallengeListApi(APIView):
    permission_classes = [IsStaff]

    def get(self, request):
        return Response(ChallengeListItemSerializer(challenge_stats_list(user=request.user), many=True).data)


class ChallengeDetailApi(APIView):
    permission_classes = [IsStaff]

    def get(self, request, challenge_id: int):
        return _detail_response(user=request.user, challenge_id=challenge_id)


class ChallengeCreateApi(APIView):
    permission_classes = [IsStaff]

    def post(self, request):
        serializer = ChallengeInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        challenge = challenge_create(user=request.user, data=serializer.validated_data)
        return _detail_response(user=request.user, challenge_id=challenge.id, status_code=status.HTTP_201_CREATED)


class ChallengeUpdateApi(APIView):
    permission_classes = [IsStaff]

    def post(self, request, challenge_id: int):
        serializer = ChallengeInputSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        challenge = challenge_update(user=request.user, challenge_id=challenge_id, data=serializer.validated_data)
        return _detail_response(user=request.user, challenge_id=challenge.id)


class ChallengeOpenApi(APIView):
    permission_classes = [IsStaff]

    def post(self, request, challenge_id: int):
        round_open(user=request.user, challenge_id=challenge_id)
        return _detail_response(user=request.user, challenge_id=challenge_id)


class ChallengeStartVotingApi(APIView):
    permission_classes = [IsStaff]

    def post(self, request, challenge_id: int):
        round_start_voting(user=request.user, challenge_id=challenge_id)
        return _detail_response(user=request.user, challenge_id=challenge_id)


class ChallengeCloseApi(APIView):
    permission_classes = [IsStaff]

    def post(self, request, challenge_id: int):
        round_close(user=request.user, challenge_id=challenge_id)
        return _detail_response(user=request.user, challenge_id=challenge_id)
