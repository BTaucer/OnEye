from django.conf import settings
from django.db import models
from django.db.models import Q

from apps.core.models import BaseModel


class VoteQuerySet(models.QuerySet):
    def visible_to(self, user) -> "VoteQuerySet":
        """Votes of others are never visible to players."""
        if user is None or (user.is_authenticated and user.is_staff):
            return self
        if not user.is_authenticated:
            return self.none()
        return self.filter(user=user)


class Vote(BaseModel):
    class Decision(models.TextChoices):
        ACCEPT = "accept"
        REJECT = "reject"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="votes")
    item = models.ForeignKey("juries.JuryItem", on_delete=models.CASCADE, related_name="votes")
    decision = models.CharField(max_length=6, choices=Decision.choices)
    confidence = models.PositiveSmallIntegerField(null=True, blank=True)

    objects = VoteQuerySet.as_manager()

    class Meta:
        ordering = ["id"]
        constraints = [
            models.UniqueConstraint(fields=["user", "item"], name="vote_one_per_user_item"),
            models.CheckConstraint(
                condition=Q(confidence__isnull=True) | Q(confidence__gte=1, confidence__lte=3),
                name="vote_confidence_1_to_3",
            ),
        ]
