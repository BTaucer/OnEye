from django.conf import settings
from django.db import models

from apps.core.models import BaseModel


class JuryMemberQuerySet(models.QuerySet):
    def visible_to(self, user) -> "JuryMemberQuerySet":
        if user is None or (user.is_authenticated and user.is_staff):
            return self
        if not user.is_authenticated:
            return self.none()
        return self.filter(user=user)


class JuryMember(BaseModel):
    challenge = models.ForeignKey("challenges.Challenge", on_delete=models.CASCADE, related_name="jury_members")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="jury_memberships")

    objects = JuryMemberQuerySet.as_manager()

    class Meta:
        ordering = ["id"]
        constraints = [
            models.UniqueConstraint(fields=["challenge", "user"], name="jury_member_unique_challenge_user"),
        ]
