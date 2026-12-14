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
