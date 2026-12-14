from rest_framework import serializers


class ContentPlayerOutputSerializer(serializers.Serializer):
    """Player-facing content: never includes `origin`."""

    id = serializers.IntegerField()
    image_url = serializers.SerializerMethodField()

    def get_image_url(self, content) -> str:
        return content.image.url
