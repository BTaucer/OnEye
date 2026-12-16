from rest_framework import serializers

from apps.challenges.serializers import SubmissionOutputSerializer


class TodayChallengeSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    date = serializers.DateField()
    title = serializers.CharField()
    status = serializers.CharField()
    opens_at = serializers.DateTimeField()
    closes_at = serializers.DateTimeField()


class TodayProgressSerializer(serializers.Serializer):
    voted = serializers.IntegerField()
    total = serializers.IntegerField()


class TodayStepSerializer(serializers.Serializer):
    key = serializers.CharField()
    deadline = serializers.DateTimeField(allow_null=True)


class TodayNextChallengeSerializer(serializers.Serializer):
    date = serializers.DateField()
    title = serializers.CharField()
    opens_at = serializers.DateTimeField()


class TodayOutputSerializer(serializers.Serializer):
    challenge = TodayChallengeSerializer(allow_null=True)
    my_submission = SubmissionOutputSerializer(allow_null=True)
    progress = TodayProgressSerializer(allow_null=True)
    step = TodayStepSerializer()
    next_challenge = TodayNextChallengeSerializer(allow_null=True)
    total_points = serializers.IntegerField()
    rank = serializers.IntegerField(allow_null=True)
    leaderboard_top = serializers.SerializerMethodField()
    last_revealed_challenge_id = serializers.IntegerField(allow_null=True)

    def get_leaderboard_top(self, today: dict) -> list[dict]:
        user_id = self.context["user_id"]
        return [
            {"rank": row.rank, "nickname": row.nickname, "points": row.points, "is_me": row.pk == user_id}
            for row in today["leaderboard_top"]
        ]


class RevealItemSerializer(serializers.Serializer):
    item_id = serializers.IntegerField(source="id")
    image_url = serializers.SerializerMethodField()
    origin = serializers.CharField(source="content.origin")
    decision = serializers.CharField()
    accept_count = serializers.IntegerField()
    reject_count = serializers.IntegerField()
    my_vote = serializers.CharField(allow_null=True)
    my_vote_correct = serializers.BooleanField(allow_null=True)
    i_submitted = serializers.BooleanField()
    submitted_by_count = serializers.IntegerField()

    def get_image_url(self, item) -> str:
        return item.content.image.url


class RevealOutputSerializer(serializers.Serializer):
    challenge = serializers.SerializerMethodField()
    items = RevealItemSerializer(many=True)
    my_points = serializers.DictField()

    def get_challenge(self, reveal: dict) -> dict:
        challenge = reveal["challenge"]
        return {"id": challenge.id, "date": challenge.date, "title": challenge.title}


class MyResultItemSerializer(serializers.Serializer):
    item_id = serializers.IntegerField(source="id")
    image_url = serializers.SerializerMethodField()
    origin = serializers.CharField(source="content.origin")
    my_vote = serializers.CharField()
    my_vote_correct = serializers.BooleanField()
    i_submitted = serializers.BooleanField()

    def get_image_url(self, item) -> str:
        return item.content.image.url


class MyResultOutputSerializer(serializers.Serializer):
    items = MyResultItemSerializer(many=True)
    correct = serializers.IntegerField()
    total = serializers.IntegerField()
