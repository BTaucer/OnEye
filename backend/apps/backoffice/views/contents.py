from rest_framework import serializers, status
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.backoffice.permissions import IsStaff
from apps.contents.models import Content
from apps.contents.selectors import content_list_with_usage
from apps.contents.services import content_create, content_remove, content_update
from apps.game.services import content_pool_clear


class ContentOutputSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    image_url = serializers.SerializerMethodField()
    origin = serializers.CharField()
    title = serializers.CharField()
    category = serializers.CharField()
    is_removed = serializers.BooleanField()
    served = serializers.BooleanField()
    created_at = serializers.DateTimeField()
    used_in_count = serializers.IntegerField(default=0)

    def get_image_url(self, content) -> str:
        return content.image.url


class ContentListApi(APIView):
    permission_classes = [IsStaff]

    class FilterSerializer(serializers.Serializer):
        origin = serializers.ChoiceField(choices=Content.Origin.choices, required=False)
        include_removed = serializers.BooleanField(required=False, default=False)
        unused = serializers.BooleanField(required=False, default=False)

    def get(self, request):
        filters = self.FilterSerializer(data=request.query_params)
        filters.is_valid(raise_exception=True)
        contents = content_list_with_usage(user=request.user, filters=filters.validated_data)
        return Response(ContentOutputSerializer(contents, many=True).data)


class ContentCreateApi(APIView):
    permission_classes = [IsStaff]
    parser_classes = [MultiPartParser, FormParser]

    class InputSerializer(serializers.Serializer):
        image = serializers.FileField()
        origin = serializers.ChoiceField(choices=Content.Origin.choices)
        title = serializers.CharField(max_length=200, required=False, allow_blank=True, default="")
        category = serializers.CharField(max_length=100, required=False, allow_blank=True, default="")

    def post(self, request):
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        content = content_create(user=request.user, **serializer.validated_data)
        return Response(ContentOutputSerializer(content).data, status=status.HTTP_201_CREATED)


class ContentUpdateApi(APIView):
    permission_classes = [IsStaff]

    class InputSerializer(serializers.Serializer):
        title = serializers.CharField(max_length=200, required=False, allow_blank=True)
        category = serializers.CharField(max_length=100, required=False, allow_blank=True)
        origin = serializers.ChoiceField(choices=Content.Origin.choices, required=False)

    def post(self, request, content_id: int):
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        content = content_update(user=request.user, content_id=content_id, data=serializer.validated_data)
        return Response(ContentOutputSerializer(content).data)


class ContentRemoveApi(APIView):
    permission_classes = [IsStaff]

    def post(self, request, content_id: int):
        content = content_remove(user=request.user, content_id=content_id)
        return Response(ContentOutputSerializer(content).data)


class ContentRemoveAllApi(APIView):
    """Going live: remove every image and the untouched drafts (open and revealed rounds stay)."""

    permission_classes = [IsStaff]

    def post(self, request):
        return Response(content_pool_clear(user=request.user))
