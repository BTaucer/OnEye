from django.db import models
from django.db.models import F, Q

from apps.core.models import BaseModel


class ChallengeQuerySet(models.QuerySet):
    def visible_to(self, user) -> "ChallengeQuerySet":
        if user is None or (user.is_authenticated and user.is_staff):
            return self
        if not user.is_authenticated:
            return self.none()
        return self.exclude(status=Challenge.Status.DRAFT)

    def open(self) -> "ChallengeQuerySet":
        return self.filter(status=Challenge.Status.OPEN)

    def revealed(self) -> "ChallengeQuerySet":
        return self.filter(status=Challenge.Status.REVEALED)


class Challenge(BaseModel):
    class Status(models.TextChoices):
        DRAFT = "draft"
        OPEN = "open"
        REVEALED = "revealed"

    date = models.DateField(unique=True)
    title = models.CharField(max_length=200)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT, db_index=True)
    ai_options = models.ManyToManyField("contents.Content", related_name="ai_challenges", blank=True)
    real_contents = models.ManyToManyField("contents.Content", related_name="real_challenges", blank=True)
    opens_at = models.DateTimeField()
    closes_at = models.DateTimeField()

    objects = ChallengeQuerySet.as_manager()

    class Meta:
        ordering = ["-date", "-id"]
        constraints = [
            models.CheckConstraint(condition=Q(opens_at__lt=F("closes_at")), name="challenge_opens_before_closes"),
        ]

    def __str__(self) -> str:
        return f"{self.date} {self.title}"
