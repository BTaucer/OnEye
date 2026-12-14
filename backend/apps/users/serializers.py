from rest_framework import serializers


class MeOutputSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    email = serializers.EmailField()
    nickname = serializers.CharField()
    is_staff = serializers.BooleanField()
    has_consented = serializers.BooleanField()
