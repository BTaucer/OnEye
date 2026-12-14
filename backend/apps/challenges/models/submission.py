from django.conf import settings
from django.db import models

from apps.core.models import BaseModel


class SubmissionQuerySet(models.QuerySet):
    def visible_to(self, user) -> "SubmissionQuerySet":
        if user is None or (user.is_authenticated and user.is_staff):
            return self
        if not user.is_authenticated:
            return self.none()
        return self.filter(user=user)


class Submission(BaseModel):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="submissions")
    challenge = models.ForeignKey("challenges.Challenge", on_delete=models.CASCADE, related_name="submissions")
    content = models.ForeignKey("contents.Content", on_delete=models.CASCADE, related_name="submissions")

    objects = SubmissionQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.UniqueConstraint(fields=["user", "challenge"], name="submission_one_per_user_challenge"),
        ]

    def __str__(self) -> str:
        return f"{self.user_id} -> {self.content_id} ({self.challenge_id})"
