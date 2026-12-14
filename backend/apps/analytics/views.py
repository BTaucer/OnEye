from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.analytics.models import ActivityEvent
from apps.analytics.services import activity_event_record
from apps.users.permissions import IsConsented


class ActivityEventCreateApi(APIView):
    permission_classes = [IsConsented]

    class InputSerializer(serializers.Serializer):
        event = serializers.ChoiceField(choices=[e.value for e in ActivityEvent.CLIENT_EVENTS])
        challenge_id = serializers.IntegerField(required=False, allow_null=True, min_value=1)

    def post(self, request):
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        activity_event_record(user=request.user, **serializer.validated_data)
        return Response(status=status.HTTP_204_NO_CONTENT)
