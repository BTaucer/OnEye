from django.db import models
from django.db.models import Exists, OuterRef, Q

from apps.core.models import BaseModel


class JuryItemQuerySet(models.QuerySet):
    def visible_to(self, user) -> "JuryItemQuerySet":
        """Players see items of revealed rounds, and of a voting round when they are on its jury."""
        from apps.juries.models.jury_member import JuryMember

        if user is None or (user.is_authenticated and user.is_staff):
            return self
        if not user.is_authenticated:
            return self.none()
        member = JuryMember.objects.filter(challenge=OuterRef("challenge_id"), user=user)
        return self.filter(
            Q(challenge__status="revealed") | (Q(challenge__status="voting") & Exists(member))
        )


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
