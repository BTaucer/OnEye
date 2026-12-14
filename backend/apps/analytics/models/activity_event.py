from django.conf import settings
from django.db import models

from apps.core.models import BaseModel


class ActivityEventQuerySet(models.QuerySet):
    def visible_to(self, user) -> "ActivityEventQuerySet":
        # Raw events are analytics data: system actor and staff only.
        if user is None or (user.is_authenticated and user.is_staff):
            return self
        return self.none()


class ActivityEvent(BaseModel):
    class Event(models.TextChoices):
        LOGIN = "login"
        APP_OPEN = "app_open"
        CHALLENGE_VIEW = "challenge_view"
        SUBMISSION = "submission"
        VOTE = "vote"
        REVEAL_VIEW = "reveal_view"
        RULES_VIEW = "rules_view"

    CLIENT_EVENTS = (Event.APP_OPEN, Event.CHALLENGE_VIEW, Event.REVEAL_VIEW, Event.RULES_VIEW)

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="activity_events")
    event = models.CharField(max_length=30, choices=Event.choices)
    # Plain id (no FK): analytics must not block on the challenges app.
    challenge_id = models.PositiveBigIntegerField(null=True, blank=True)

    objects = ActivityEventQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["event", "created_at"])]

    def __str__(self) -> str:
        return f"{self.event} by {self.user_id}"
