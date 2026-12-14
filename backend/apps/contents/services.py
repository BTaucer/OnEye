from django.core.exceptions import PermissionDenied
from django.db import transaction

from apps.contents.images import image_reencode_webp
from apps.contents.models import Content, Report
from apps.contents.policies import ContentPolicy
from apps.contents.selectors import (
    content_get,
    content_started_usage_count,
    report_get,
)
from apps.core.exceptions import ApplicationError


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
