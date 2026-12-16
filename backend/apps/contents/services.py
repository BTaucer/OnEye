from datetime import date, timedelta

from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.utils import timezone

from apps.contents.images import image_reencode_webp
from apps.contents.models import Content, Report
from apps.contents.policies import ContentPolicy
from apps.contents.selectors import (
    content_get,
    content_list,
    content_pool_list,
    content_recent_list,
    content_started_usage_count,
    report_get,
)
from apps.core.exceptions import ApplicationError


RECENT_DAYS = 7  # contents of challenges this recent are only chosen as a last resort


def _manage_check(*, user) -> None:
    if not ContentPolicy.can_manage(user=user):
        raise PermissionDenied


@transaction.atomic
def content_create(*, user, image, origin: str, title: str = "", category: str = "") -> Content:
    _manage_check(user=user)
    content = Content(origin=origin, title=title, category=category)
    content.image = image_reencode_webp(upload=image)
    content.full_clean()
    content.save()
    return content


@transaction.atomic
def content_update(*, user, content_id: int, data: dict) -> Content:
    _manage_check(user=user)
    content = content_get(user=user, content_id=content_id, for_update=True)
    if "origin" in data and data["origin"] != content.origin:
        if content_started_usage_count(user=user, content_id=content_id) > 0:
            raise ApplicationError("Podrijetlo se ne može promijeniti nakon što je sadržaj korišten u izazovu.")

    fields = [f for f in ("title", "category", "origin") if f in data]
    for field in fields:
        setattr(content, field, data[field])
    content.full_clean()
    content.save(update_fields=[*fields, "updated_at"])
    return content


@transaction.atomic
def content_served_mark(*, user, content_ids: list[int]) -> int:
    """Mark contents as used in the current image cycle (e.g. when an admin puts them in a challenge)."""
    _manage_check(user=user)
    return content_list(user=user, filters={"include_removed": True}).filter(id__in=content_ids).update(served=True)


def _origin_pick(*, user, origin: str, count: int, day: date, exclude: list[int]) -> tuple[list[int], bool]:
    """Pick `count` ids of one origin and tell whether a new cycle started. Rows are already locked."""
    pool = content_pool_list(user=user, origin=origin).exclude(id__in=exclude)
    fresh = list(pool.filter(served=False).order_by("?").values_list("id", flat=True)[:count])
    if len(fresh) == count:
        return fresh, False
    rest = pool.exclude(id__in=fresh)
    recent = content_recent_list(user=user, origin=origin, since=day - timedelta(days=RECENT_DAYS)).values("id")
    need = count - len(fresh)
    filler = list(rest.exclude(id__in=recent).order_by("?").values_list("id", flat=True)[:need])
    if len(filler) < need:  # last resort: contents shown in the last days
        taken = [*fresh, *filler]
        filler += list(
            rest.exclude(id__in=taken).order_by("?").values_list("id", flat=True)[: need - len(filler)]
        )
    return [*fresh, *filler], True


@transaction.atomic
def content_pool_lock(*, user) -> None:
    """Lock the pool rows (both origins, in id order) until the end of the transaction.

    Two schedulers preparing the same day queue up here; the second one then sees the first one's round.
    """
    _manage_check(user=user)
    for origin in (Content.Origin.AI, Content.Origin.REAL):
        list(content_pool_list(user=user, origin=origin, for_update=True).values_list("id", flat=True))


@transaction.atomic
def content_day_pick(
    *, user, day: date, ai_count: int, real_count: int, exclude_ids: list[int] | None = None
) -> tuple[list[int], list[int]] | None:
    """Choose and mark the images of one day, AI and real separately (see PLAN section 10, image cycles).

    `exclude_ids` are never chosen (images the day already has). Returns `(ai_ids, real_ids)`, or None, with no
    change at all, when either origin has fewer candidates than it needs. Rows are locked, and choosing and
    marking share one transaction.
    """
    content_pool_lock(user=user)
    exclude = list(exclude_ids or [])
    wanted = {Content.Origin.AI: ai_count, Content.Origin.REAL: real_count}
    for origin, count in wanted.items():
        if content_pool_list(user=user, origin=origin).exclude(id__in=exclude).count() < count:
            return None
    picks = {}
    for origin, count in wanted.items():
        ids, new_cycle = _origin_pick(user=user, origin=origin, count=count, day=day, exclude=exclude)
        if new_cycle:  # the counter resets: everything of this origin is unused again
            content_list(user=user, filters={"origin": origin, "include_removed": True}).update(served=False)
        picks[origin] = ids
    content_served_mark(user=user, content_ids=[*picks[Content.Origin.AI], *picks[Content.Origin.REAL]])
    return picks[Content.Origin.AI], picks[Content.Origin.REAL]


@transaction.atomic
def content_remove_all(*, user) -> int:
    """Soft-remove every content that is not removed yet; returns how many. Locks the pool first."""
    _manage_check(user=user)
    content_pool_lock(user=user)
    return content_list(user=user).update(is_removed=True, updated_at=timezone.now())


@transaction.atomic
def content_remove(*, user, content_id: int) -> Content:
    _manage_check(user=user)
    content = content_get(user=user, content_id=content_id, for_update=True)
    content.is_removed = True
    content.save(update_fields=["is_removed", "updated_at"])
    return content


@transaction.atomic
def report_create(*, user, content_id: int, reason: str, challenge_id: int | None = None) -> Report:
    content = content_get(user=user, content_id=content_id)
    report = Report(user=user, content=content, reason=reason, challenge_id=challenge_id)
    report.full_clean()
    report.save()
    return report


@transaction.atomic
def report_resolve(*, user, report_id: int, remove_content: bool = False) -> Report:
    _manage_check(user=user)
    report = report_get(user=user, report_id=report_id, for_update=True)
    if report.status == Report.Status.RESOLVED:
        raise ApplicationError("Prijava je već riješena.")
    if remove_content:
        content_remove(user=user, content_id=report.content_id)
    report.status = Report.Status.RESOLVED
    report.resolved_by = user
    report.save(update_fields=["status", "resolved_by", "updated_at"])
    return report
