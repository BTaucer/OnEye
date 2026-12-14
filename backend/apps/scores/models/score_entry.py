from django.conf import settings
from django.db import models
from django.db.models import Q

from apps.core.models import BaseModel


class ScoreEntryQuerySet(models.QuerySet):
    def visible_to(self, user) -> "ScoreEntryQuerySet":
        if user is None or (user.is_authenticated and user.is_staff):
            return self
        if not user.is_authenticated:
            return self.none()
        return self.filter(user=user)


class ScoreEntry(BaseModel):
    """Append-only points ledger. Totals are always a `Sum` over it."""

    class Role(models.TextChoices):
        PLAYER = "player"
        JUROR = "juror"
        ADJUSTMENT = "adjustment"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="score_entries")
    challenge = models.ForeignKey("challenges.Challenge", on_delete=models.CASCADE, related_name="score_entries")
    role = models.CharField(max_length=10, choices=Role.choices)
    points = models.IntegerField()
    item = models.ForeignKey("juries.JuryItem", null=True, blank=True, on_delete=models.CASCADE, related_name="score_entries")
    reason = models.CharField(max_length=500, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    objects = ScoreEntryQuerySet.as_manager()

    class Meta:
        ordering = ["id"]
        constraints = [
            # Closing a round twice can never award the same item to the same user and role twice.
            models.UniqueConstraint(
                fields=["user", "item", "role"],
                condition=Q(item__isnull=False),
                name="score_entry_unique_user_item_role",
            ),
            models.CheckConstraint(
                condition=~Q(role="adjustment") | ~Q(reason=""),
                name="score_entry_adjustment_needs_reason",
            ),
        ]
