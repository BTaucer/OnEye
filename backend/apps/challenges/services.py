from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.analytics.services import activity_event_record
from apps.challenges.models import Challenge, Submission
from apps.challenges.policies import manage_check, player_check
from apps.challenges.selectors import challenge_get, challenge_option_list, submission_find
from apps.contents.models import Content
from apps.contents.selectors import content_list
from apps.core.exceptions import ApplicationError

EDITABLE_FIELDS = ["date", "title", "selection_starts_at", "selection_ends_at", "voting_ends_at", "jury_size"]

NEXT_STATUS = {
    Challenge.Status.DRAFT: Challenge.Status.SELECTION,
    Challenge.Status.SELECTION: Challenge.Status.VOTING,
    Challenge.Status.VOTING: Challenge.Status.REVEALED,
}


def _contents_check(*, ids: list[int], origin: str, label: str) -> list[int]:
    unique_ids = sorted(set(ids))
    found = content_list(user=None, filters={"origin": origin}).filter(id__in=unique_ids).count()
    if found != len(unique_ids):
        raise ApplicationError(f"{label} moraju postojati, biti neuklonjeni i odgovarajućeg izvora.")
    return unique_ids


def _challenge_fields_apply(*, challenge: Challenge, data: dict) -> None:
    for field in EDITABLE_FIELDS:
        if field in data:
            setattr(challenge, field, data[field])
    if None in (challenge.selection_starts_at, challenge.selection_ends_at, challenge.voting_ends_at):
        raise ApplicationError("Početak odabira, kraj odabira i kraj glasanja su obavezni.")
    if not challenge.selection_starts_at < challenge.selection_ends_at < challenge.voting_ends_at:
        raise ApplicationError("Redoslijed mora biti: početak odabira, kraj odabira, kraj glasanja.")
    challenge.full_clean()
    challenge.save()
    if "ai_option_ids" in data:
        challenge.ai_options.set(_contents_check(ids=data["ai_option_ids"], origin=Content.Origin.AI, label="AI slike"))
    if "real_content_ids" in data:
        challenge.real_contents.set(
            _contents_check(ids=data["real_content_ids"], origin=Content.Origin.REAL, label="Prave slike")
        )


@transaction.atomic
def challenge_create(*, user, data: dict) -> Challenge:
    manage_check(user=user)
    challenge = Challenge(status=Challenge.Status.DRAFT)
    _challenge_fields_apply(challenge=challenge, data=data)
    return challenge


@transaction.atomic
def challenge_update(*, user, challenge_id: int, data: dict) -> Challenge:
    manage_check(user=user)
    challenge = challenge_get(user=user, challenge_id=challenge_id, for_update=True)
    if challenge.status != Challenge.Status.DRAFT:
        raise ApplicationError("Izazov se može uređivati samo dok je u izradi.")
    _challenge_fields_apply(challenge=challenge, data=data)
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
    if challenge.status != Challenge.Status.SELECTION or timezone.now() >= challenge.selection_ends_at:
        raise ApplicationError("Odabir slike trenutno nije otvoren.")
    if submission_find(user=user, challenge_id=challenge.id, user_id=user.id):
        raise ApplicationError("Već ste odabrali sliku za ovaj izazov.")
    content = challenge_option_list(user=user, challenge_id=challenge.id).filter(pk=content_id).first()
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
