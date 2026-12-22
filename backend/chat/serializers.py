from django.conf import settings
from rest_framework import serializers

from .models import ChatMessage, ChatSession

DEFAULT_ALLOWED_GEMINI_MODELS = ("gemini-2.5-flash", "gemini-3-flash-preview")


class ChatMessageSerializer(serializers.ModelSerializer):
    created_at = serializers.DateTimeField(format="%H:%M %d-%m-%Y")

    class Meta:
        model = ChatMessage
        fields = ("id", "sender_role", "content", "created_at")


class ChatSessionSerializer(serializers.ModelSerializer):
    course_name = serializers.CharField(source="course.name", read_only=True)

    class Meta:
        model = ChatSession
        fields = ("id", "course", "course_name", "title", "created_at")


class ChatInputSerializer(serializers.Serializer):
    course_id = serializers.IntegerField()
    message = serializers.CharField(max_length=2000)
    session_id = serializers.IntegerField(required=False, allow_null=True)
    model_name = serializers.CharField(
        required=False,
        allow_null=True,
        allow_blank=True,
        default="gemini-2.5-flash",
    )

    def validate_model_name(self, value):
        allowed = getattr(settings, "ALLOWED_GEMINI_MODELS", DEFAULT_ALLOWED_GEMINI_MODELS)
        if not value or not value.strip():
            return allowed[0] if allowed else "gemini-2.5-flash"
        cleaned = value.strip()
        if cleaned not in allowed:
            raise serializers.ValidationError(
                f"Model '{cleaned}' is not allowed. Choose one of: {', '.join(allowed)}."
            )
        return cleaned
