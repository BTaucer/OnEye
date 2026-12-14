from django.conf import settings
from django.db import models
from django.db.models import Q

from apps.core.models import BaseModel


class ReportQuerySet(models.QuerySet):
    def visible_to(self, user) -> "ReportQuerySet":
        if user is None or (user.is_authenticated and user.is_staff):
            return self
        if not user.is_authenticated:
            return self.none()
        return self.filter(user=user)


class Report(BaseModel):
    class Status(models.TextChoices):
        OPEN = "open"
        RESOLVED = "resolved"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="reports")
    content = models.ForeignKey("contents.Content", on_delete=models.CASCADE, related_name="reports")
    # Plain id (no FK): contents sits below challenges in the app DAG.
    challenge_id = models.PositiveBigIntegerField(null=True, blank=True)
    reason = models.CharField(max_length=500)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.OPEN)
    resolved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    objects = ReportQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "content"],
                condition=Q(status="open"),
                name="report_one_open_per_user_content",
                violation_error_message="Već ste prijavili ovaj sadržaj.",
            )
        ]
