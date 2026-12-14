from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.backoffice.permissions import IsStaff
from apps.users.selectors import user_list
from apps.users.services import user_ban, user_unban


class UserOutputSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    nickname = serializers.CharField()
    email = serializers.EmailField()
    is_staff = serializers.BooleanField()
    is_active = serializers.BooleanField()
    date_joined = serializers.DateTimeField()
    last_seen_at = serializers.DateTimeField(allow_null=True)


class UserListApi(APIView):
    permission_classes = [IsStaff]

    def get(self, request):
        return Response(UserOutputSerializer(user_list(user=request.user), many=True).data)


class UserBanApi(APIView):
    permission_classes = [IsStaff]

    def post(self, request, user_id: int):
        return Response(UserOutputSerializer(user_ban(user=request.user, user_id=user_id)).data)


class UserUnbanApi(APIView):
    permission_classes = [IsStaff]

    def post(self, request, user_id: int):
        return Response(UserOutputSerializer(user_unban(user=request.user, user_id=user_id)).data)
