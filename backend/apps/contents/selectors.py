from datetime import date

from django.db.models import Count, Q
from django.shortcuts import get_object_or_404

from apps.contents.models import Content, ContentQuerySet, Report, ReportQuerySet


def content_list(*, user, filters: dict | None = None) -> ContentQuerySet:
    filters = filters or {}
    qs = Content.objects.visible_to(user)
    if origin := filters.get("origin"):
        qs = qs.filter(origin=origin)
    if not filters.get("include_removed"):
        qs = qs.filter(is_removed=False)
    return qs


def content_list_with_usage(*, user, filters: dict | None = None) -> ContentQuerySet:
    qs = content_list(user=user, filters=filters).with_usage()
    if (filters or {}).get("unused"):
        qs = qs.filter(used_in_count=0)
    return qs


def content_pool_stats(*, user) -> dict:
    """Per origin, how many images are left in this cycle and how many exist: `{ai, real, ai_total, real_total}`."""
    ai, real = Q(origin=Content.Origin.AI), Q(origin=Content.Origin.REAL)
    fresh = Q(served=False)
    return content_list(user=user).aggregate(
        ai=Count("id", filter=ai & fresh),
        real=Count("id", filter=real & fresh),
        ai_total=Count("id", filter=ai),
        real_total=Count("id", filter=real),
    )


def content_pool_list(*, user, origin: str, for_update: bool = False) -> ContentQuerySet:
    """Non-removed contents of one origin, ordered by id (a stable lock order)."""
    qs = content_list(user=user, filters={"origin": origin}).order_by("id")
    return qs.select_for_update() if for_update else qs


def content_recent_list(*, user, origin: str, since: date) -> ContentQuerySet:
    """Contents of one origin that sit in a challenge dated `since` or later."""
    return content_list(user=user, filters={"origin": origin}).filter(
        Q(ai_challenges__date__gte=since) | Q(real_challenges__date__gte=since)
    )


def content_get(*, user, content_id: int, for_update: bool = False) -> Content:
    qs = Content.objects.visible_to(user)
    if for_update:
        qs = qs.select_for_update()
    return get_object_or_404(qs, pk=content_id)


def content_started_usage_count(*, user, content_id: int) -> int:
    """How many non-draft challenges use this content."""
    return get_object_or_404(content_list_with_usage(user=user, filters={"include_removed": True}), pk=content_id).used_in_started_count


def report_list(*, user, filters: dict | None = None) -> ReportQuerySet:
    qs = Report.objects.visible_to(user).select_related("user", "content")
    if status := (filters or {}).get("status"):
        qs = qs.filter(status=status)
    return qs


def report_get(*, user, report_id: int, for_update: bool = False) -> Report:
    qs = Report.objects.visible_to(user)
    if for_update:
        qs = qs.select_for_update()
    return get_object_or_404(qs, pk=report_id)
