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

    def running(self) -> "ChallengeQuerySet":
        return self.filter(status__in=[Challenge.Status.SELECTION, Challenge.Status.VOTING])

    def revealed(self) -> "ChallengeQuerySet":
        return self.filter(status=Challenge.Status.REVEALED)


class Challenge(BaseModel):
    class Status(models.TextChoices):
        DRAFT = "draft"
        SELECTION = "selection"
        VOTING = "voting"
        REVEALED = "revealed"

    date = models.DateField(unique=True)
    title = models.CharField(max_length=200)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT, db_index=True)
    ai_options = models.ManyToManyField("contents.Content", related_name="ai_challenges", blank=True)
    real_contents = models.ManyToManyField("contents.Content", related_name="real_challenges", blank=True)
    selection_starts_at = models.DateTimeField()
    selection_ends_at = models.DateTimeField()
    voting_ends_at = models.DateTimeField()
    jury_size = models.PositiveIntegerField(null=True, blank=True)  # null = automatic

    objects = ChallengeQuerySet.as_manager()

    class Meta:
        ordering = ["-date", "-id"]
        constraints = [
            models.CheckConstraint(
                condition=Q(selection_starts_at__lt=F("selection_ends_at"))
                & Q(selection_ends_at__lt=F("voting_ends_at")),
                name="challenge_times_ordered",
            ),
            models.CheckConstraint(
                condition=Q(jury_size__isnull=True) | Q(jury_size__gte=1), name="challenge_jury_size_positive"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.date} {self.title}"
