from django.db import models

from apps.core.models import BaseModel


class JuryItemQuerySet(models.QuerySet):
    def visible_to(self, user) -> "JuryItemQuerySet":
        """Players see items of open and revealed rounds."""
        if user is None or (user.is_authenticated and user.is_staff):
            return self
        if not user.is_authenticated:
            return self.none()
        return self.filter(challenge__status__in=["open", "revealed"])


class JuryItem(BaseModel):
    class Decision(models.TextChoices):
        PENDING = "pending"
        ACCEPTED = "accepted"
        REJECTED = "rejected"
        NO_MAJORITY = "no_majority"

    challenge = models.ForeignKey("challenges.Challenge", on_delete=models.CASCADE, related_name="jury_items")
    content = models.ForeignKey("contents.Content", on_delete=models.CASCADE, related_name="jury_items")
    position = models.PositiveIntegerField()
    accept_count = models.PositiveIntegerField(default=0)
    reject_count = models.PositiveIntegerField(default=0)
    decision = models.CharField(max_length=12, choices=Decision.choices, default=Decision.PENDING)

    objects = JuryItemQuerySet.as_manager()

    class Meta:
        ordering = ["position", "id"]
        constraints = [
            models.UniqueConstraint(fields=["challenge", "content"], name="jury_item_unique_challenge_content"),
        ]
