from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.analytics.services import activity_event_record
from apps.challenges.day import day_bounds
from apps.challenges.models import Challenge, Submission
from apps.challenges.policies import manage_check, player_check
from apps.challenges.selectors import challenge_get, challenge_list, challenge_pick_option_list, submission_find
from apps.contents.models import Content
from apps.contents.selectors import content_list
from apps.contents.services import content_served_mark
from apps.core.exceptions import ApplicationError

EDITABLE_FIELDS = ["date", "title", "opens_at", "closes_at"]

NEXT_STATUS = {
    Challenge.Status.DRAFT: Challenge.Status.OPEN,
    Challenge.Status.OPEN: Challenge.Status.REVEALED,
}


def _contents_check(*, ids: list[int], origin: str, label: str) -> list[int]:
    unique_ids = sorted(set(ids))
    found = content_list(user=None, filters={"origin": origin}).filter(id__in=unique_ids).count()
    if found != len(unique_ids):
        raise ApplicationError(f"{label} moraju postojati, biti neuklonjeni i odgovarajućeg izvora.")
    return unique_ids


def _challenge_fields_apply(*, user, challenge: Challenge, data: dict) -> None:
    old_date = challenge.date
    for field in EDITABLE_FIELDS:
        if field in data:
            setattr(challenge, field, data[field])
    if challenge.date is None:
        raise ApplicationError("Datum je obavezan.")
    no_times_sent = "opens_at" not in data and "closes_at" not in data
    if challenge.opens_at is None or challenge.closes_at is None or (no_times_sent and challenge.date != old_date):
        challenge.opens_at, challenge.closes_at = day_bounds(day=challenge.date)  # default: the whole day
    if not challenge.opens_at < challenge.closes_at:
        raise ApplicationError("Početak mora biti prije kraja.")
    challenge.full_clean()
    challenge.save()
    if "ai_option_ids" in data:
        ids = _contents_check(ids=data["ai_option_ids"], origin=Content.Origin.AI, label="AI slike")
        challenge.ai_options.set(ids)
        content_served_mark(user=user, content_ids=ids)
    if "real_content_ids" in data:
        ids = _contents_check(ids=data["real_content_ids"], origin=Content.Origin.REAL, label="Prave slike")
        challenge.real_contents.set(ids)
        content_served_mark(user=user, content_ids=ids)


@transaction.atomic
def challenge_create(*, user, data: dict) -> Challenge:
    manage_check(user=user)
    challenge = Challenge(status=Challenge.Status.DRAFT)
    _challenge_fields_apply(user=user, challenge=challenge, data=data)
    return challenge


@transaction.atomic
def challenge_update(*, user, challenge_id: int, data: dict) -> Challenge:
    manage_check(user=user)
    challenge = challenge_get(user=user, challenge_id=challenge_id, for_update=True)
    if challenge.status != Challenge.Status.DRAFT:
        raise ApplicationError("Izazov se može uređivati samo dok je u izradi.")
    _challenge_fields_apply(user=user, challenge=challenge, data=data)
    return challenge


@transaction.atomic
def challenge_status_advance(*, user, challenge_id: int, to_status: str) -> Challenge:
    """Move to the next status; lifecycle orchestration lives in the game app."""
    manage_check(user=user)
    challenge = challenge_get(user=user, challenge_id=challenge_id, for_update=True)
    if NEXT_STATUS.get(challenge.status) != to_status:
        raise ApplicationError("Nedozvoljen prijelaz stanja izazova.")
    challenge.status = to_status
    challenge.save(update_fields=["status", "updated_at"])
    return challenge


@transaction.atomic
def submission_create(*, user, challenge_id: int, content_id: int) -> Submission:
    player_check(user=user)
    challenge = challenge_get(user=user, challenge_id=challenge_id, for_update=True)
    if challenge.status != Challenge.Status.OPEN or timezone.now() >= challenge.closes_at:
        raise ApplicationError("Odabir slike trenutno nije otvoren.")
    if submission_find(user=user, challenge_id=challenge.id, user_id=user.id):
        raise ApplicationError("Već ste odabrali sliku za ovaj izazov.")
    content = challenge_pick_option_list(user=user, challenge_id=challenge.id).filter(pk=content_id).first()
    if content is None:
        raise ApplicationError("Odabrana slika nije jedna od ponuđenih.")

    submission = Submission(user=user, challenge=challenge, content=content)
    try:
        with transaction.atomic():
            submission.full_clean(validate_constraints=False)
            submission.save()
    except IntegrityError as exc:
        raise ApplicationError("Već ste odabrali sliku za ovaj izazov.") from exc
    activity_event_record(user=user, event="submission", challenge_id=challenge.id)
    return submission


@transaction.atomic
def challenge_delete(*, user, challenge_id: int) -> None:
    """Remove a challenge with its submissions, jury and score rows (cascade). Used by core_seed --reset-round."""
    manage_check(user=user)
    challenge_get(user=user, challenge_id=challenge_id, for_update=True).delete()


@transaction.atomic
def challenge_draft_delete_many(*, user, challenge_ids: list[int]) -> int:
    """Delete these challenges if they are still drafts (locked first); returns how many went."""
    manage_check(user=user)
    drafts = challenge_list(user=user, filters={"status": Challenge.Status.DRAFT}).filter(id__in=challenge_ids)
    ids = list(drafts.select_for_update().values_list("id", flat=True))
    return challenge_list(user=user).filter(id__in=ids).delete()[1].get("challenges.Challenge", 0)
