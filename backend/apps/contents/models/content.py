from django.db import models
from django.db.models import Count, Q, Value

from apps.core.models import BaseModel


class ContentQuerySet(models.QuerySet):
    def visible_to(self, user) -> "ContentQuerySet":
        if user is None or (user.is_authenticated and user.is_staff):
            return self
        if not user.is_authenticated:
            return self.none()
        return self.filter(is_removed=False)

    def unused(self) -> "ContentQuerySet":
        """Never part of any challenge, drafts included."""
        return self.filter(ai_challenges__isnull=True, real_challenges__isnull=True)

    def with_usage(self) -> "ContentQuerySet":
        """Annotate `used_in_count` and `used_in_started_count` (challenges not in draft).

        The challenges app owns the M2Ms; they must use related names `ai_challenges` and
        `real_challenges`. Until that app exists both counts are 0.
        """
        relations = [
            name
            for name in ("ai_challenges", "real_challenges")
            if name in {f.name for f in self.model._meta.get_fields() if f.auto_created}
        ]
        if not relations:
            return self.annotate(used_in_count=Value(0), used_in_started_count=Value(0))
        total = sum(Count(r, distinct=True) for r in relations)
        started = sum(Count(r, filter=~Q(**{f"{r}__status": "draft"}), distinct=True) for r in relations)
        return self.annotate(used_in_count=total, used_in_started_count=started)


class Content(BaseModel):
    class Origin(models.TextChoices):
        AI = "ai"
        REAL = "real"

    image = models.ImageField(upload_to="contents/")
    origin = models.CharField(max_length=4, choices=Origin.choices)
    title = models.CharField(max_length=200, blank=True)
    category = models.CharField(max_length=100, blank=True)
    is_removed = models.BooleanField(default=False)
    served = models.BooleanField(default=False)  # used in the current image cycle

    objects = ContentQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self) -> str:
        return self.title or f"Content {self.pk}"
