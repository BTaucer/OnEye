from rest_framework import serializers


class SubmissionOutputSerializer(serializers.Serializer):
    content_id = serializers.IntegerField()
    image_url = serializers.SerializerMethodField()
    submitted_at = serializers.DateTimeField(source="created_at")

    def get_image_url(self, submission) -> str:
        return submission.content.image.url
