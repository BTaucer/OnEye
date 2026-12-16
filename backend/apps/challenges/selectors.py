from datetime import date, datetime

from django.db.models import Exists, OuterRef, Q
from django.shortcuts import get_object_or_404

from apps.challenges.db import SubqueryCount
from apps.challenges.models import Challenge, ChallengeQuerySet, Submission, SubmissionQuerySet
from apps.contents.models import Content, ContentQuerySet
from apps.contents.selectors import content_list


def challenge_list(*, user, filters: dict | None = None) -> ChallengeQuerySet:
    qs = Challenge.objects.visible_to(user)
    if status := (filters or {}).get("status"):
        qs = qs.filter(status=status)
    return qs.order_by("-date", "-id")


def challenge_get(*, user, challenge_id: int, for_update: bool = False) -> Challenge:
    qs = Challenge.objects.visible_to(user)
    if for_update:
        qs = qs.select_for_update()
    return get_object_or_404(qs, pk=challenge_id)


def challenge_current_get(*, user) -> Challenge | None:
    """Newest open challenge; else newest revealed; else None."""
    qs = challenge_list(user=user)
    return qs.open().first() or qs.revealed().first()


def challenge_last_revealed_get(*, user) -> Challenge | None:
    return challenge_list(user=user).revealed().first()


def challenge_option_list(*, user, challenge_id: int) -> ContentQuerySet:
    """AI options of a challenge as visible to `user` (removed contents hidden from players)."""
    return content_list(user=user).filter(ai_challenges=challenge_id).order_by("id")


PICK_MIN_OPTIONS = 2


def challenge_pick_option_list(*, user, challenge_id: int) -> ContentQuerySet:
    """The AI images a player may pick from in an open round (PLAN section 12).

    Removed images are not offered, unless fewer than `PICK_MIN_OPTIONS` would be left: then all AI images of the
    round are offered, so nobody gets stuck. The pick step and the submit service both use this selector.
    """
    alive = challenge_option_list(user=user, challenge_id=challenge_id)
    if alive.count() >= PICK_MIN_OPTIONS:
        return alive
    return Content.objects.filter(ai_challenges=challenge_id).order_by("id")


def challenge_real_content_list(*, user, challenge_id: int) -> ContentQuerySet:
    return content_list(user=user).filter(real_challenges=challenge_id).order_by("id")


def challenge_jury_content_list(*, user, challenge_id: int) -> ContentQuerySet:
    """All AI options plus all real contents of a challenge (no joins, no duplicates)."""
    ai = Challenge.ai_options.through.objects.filter(challenge_id=challenge_id, content_id=OuterRef("pk"))
    real = Challenge.real_contents.through.objects.filter(challenge_id=challenge_id, content_id=OuterRef("pk"))
    return content_list(user=user).filter(Exists(ai) | Exists(real)).order_by("id")


def challenge_due_list(*, user, now: datetime) -> ChallengeQuerySet:
    """Drafts whose opening time has passed, plus open challenges whose closing time has passed."""
    return challenge_list(user=user).filter(
        Q(status=Challenge.Status.DRAFT, opens_at__lte=now) | Q(status=Challenge.Status.OPEN, closes_at__lte=now)
    ).order_by("date", "id")


def challenge_detail_get(*, user, challenge_id: int) -> Challenge:
    qs = Challenge.objects.visible_to(user).prefetch_related("ai_options", "real_contents")
    return get_object_or_404(qs, pk=challenge_id)


def submission_list(*, user, filters: dict | None = None) -> SubmissionQuerySet:
    filters = filters or {}
    qs = Submission.objects.visible_to(user).select_related("content")
    if challenge_id := filters.get("challenge_id"):
        qs = qs.filter(challenge_id=challenge_id)
    if user_id := filters.get("user_id"):
        qs = qs.filter(user_id=user_id)
    return qs


def submission_find(*, user, challenge_id: int, user_id: int) -> Submission | None:
    return submission_list(user=user, filters={"challenge_id": challenge_id, "user_id": user_id}).first()


def challenge_next_scheduled_get(*, user, now: datetime) -> Challenge | None:
    """The next draft that is scheduled to open (soonest `opens_at` after `now`)."""
    return (
        challenge_list(user=user, filters={"status": Challenge.Status.DRAFT})
        .filter(opens_at__gt=now)
        .order_by("opens_at", "id")
        .first()
    )


def challenge_upcoming_list(*, user, first: date, last: date) -> ChallengeQuerySet:
    """Challenges dated from `first` to `last` inclusive."""
    return challenge_list(user=user).filter(date__gte=first, date__lte=last)


def challenge_draft_gap_list(*, user) -> ChallengeQuerySet:
    """Drafts that hold at least one removed image, with `removed_ai`, `alive_ai`, `removed_real`, `alive_real`."""

    def count(through, *, removed: bool):
        rows = through.objects.filter(challenge_id=OuterRef("pk"), content__is_removed=removed)
        return SubqueryCount(rows)

    ai, real = Challenge.ai_options.through, Challenge.real_contents.through
    return (
        challenge_list(user=user, filters={"status": Challenge.Status.DRAFT})
        .annotate(
            removed_ai=count(ai, removed=True),
            alive_ai=count(ai, removed=False),
            removed_real=count(real, removed=True),
            alive_real=count(real, removed=False),
        )
        .filter(Q(removed_ai__gt=0) | Q(removed_real__gt=0))
        .order_by("date", "id")
    )
