from django.utils.decorators import method_decorator
from django.views.decorators.csrf import ensure_csrf_cookie
from django.conf import settings
from rest_framework import serializers, status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.users.serializers import MeOutputSerializer
from apps.users.services import (
    user_consent_give,
    user_delete,
    user_last_seen_touch,
    user_login_dev,
    user_login_google,
    user_logout,
    user_nickname_update,
)


class AuthConfigApi(APIView):
    permission_classes = [AllowAny]

    @method_decorator(ensure_csrf_cookie)
    def get(self, request):
        return Response(
            {
                "google_client_id": settings.GOOGLE_CLIENT_ID or None,
                "dev_login_enabled": settings.DEV_LOGIN,
                "invite_required": bool(settings.INVITE_CODE),
            }
        )


class AuthGoogleApi(APIView):
    permission_classes = [AllowAny]

    class InputSerializer(serializers.Serializer):
        credential = serializers.CharField()
        invite_code = serializers.CharField(required=False, allow_blank=True)

    def post(self, request):
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = user_login_google(request=request, **serializer.validated_data)
        return Response(MeOutputSerializer(user).data)


class AuthDevLoginApi(APIView):
    permission_classes = [AllowAny]

    class InputSerializer(serializers.Serializer):
        email = serializers.EmailField()
        invite_code = serializers.CharField(required=False, allow_blank=True)

    def post(self, request):
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = user_login_dev(request=request, **serializer.validated_data)
        return Response(MeOutputSerializer(user).data)


class AuthLogoutApi(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        user_logout(request=request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class AuthMeApi(APIView):
    def get(self, request):
        user_last_seen_touch(user=request.user)
        return Response(MeOutputSerializer(request.user).data)


class UserConsentApi(APIView):
    def post(self, request):
        return Response(MeOutputSerializer(user_consent_give(user=request.user)).data)


class UserNicknameUpdateApi(APIView):
    class InputSerializer(serializers.Serializer):
        nickname = serializers.CharField(max_length=30)

    def post(self, request):
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = user_nickname_update(user=request.user, **serializer.validated_data)
        return Response(MeOutputSerializer(user).data)


class UserDeleteApi(APIView):
    def post(self, request):
        user_delete(request=request, user=request.user)
        return Response(status=status.HTTP_204_NO_CONTENT)
