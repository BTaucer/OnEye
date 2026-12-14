from datetime import date, datetime

from django.db.models import Exists, OuterRef, Q
from django.shortcuts import get_object_or_404

from apps.challenges.models import Challenge, ChallengeQuerySet, Submission, SubmissionQuerySet
from apps.contents.models import ContentQuerySet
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
    """Newest running challenge; else newest revealed; else None."""
    qs = challenge_list(user=user)
    return qs.running().first() or qs.revealed().first()


def challenge_last_revealed_get(*, user) -> Challenge | None:
    return challenge_list(user=user).revealed().first()


def challenge_option_list(*, user, challenge_id: int) -> ContentQuerySet:
    """AI options of a challenge as visible to `user` (removed contents hidden from players)."""
    return content_list(user=user).filter(ai_challenges=challenge_id).order_by("id")


def challenge_real_content_list(*, user, challenge_id: int) -> ContentQuerySet:
    return content_list(user=user).filter(real_challenges=challenge_id).order_by("id")


def challenge_jury_content_list(*, user, challenge_id: int) -> ContentQuerySet:
    """Distinct picked AI contents plus all real contents of a challenge (no joins, no duplicates)."""
    picked = Submission.objects.visible_to(user).filter(challenge_id=challenge_id, content_id=OuterRef("pk"))
    real = Challenge.real_contents.through.objects.filter(challenge_id=challenge_id, content_id=OuterRef("pk"))
    return content_list(user=user).filter(Exists(real) | Exists(picked)).order_by("id")


def challenge_due_list(*, user, now: datetime) -> ChallengeQuerySet:
    """Drafts whose selection start has passed, plus running challenges whose current phase has ended."""
    return challenge_list(user=user).filter(
        Q(status=Challenge.Status.DRAFT, selection_starts_at__lte=now)
        | Q(status=Challenge.Status.SELECTION, selection_ends_at__lte=now)
        | Q(status=Challenge.Status.VOTING, voting_ends_at__lte=now)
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
    """The next draft that is scheduled to open (soonest `selection_starts_at` after `now`)."""
    return (
        challenge_list(user=user, filters={"status": Challenge.Status.DRAFT})
        .filter(selection_starts_at__gt=now)
        .order_by("selection_starts_at", "id")
        .first()
    )


def challenge_upcoming_list(*, user, first: date, last: date) -> ChallengeQuerySet:
    """Challenges dated from `first` to `last` inclusive."""
    return challenge_list(user=user).filter(date__gte=first, date__lte=last)
