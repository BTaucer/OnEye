from datetime import date, timedelta

from django.utils import timezone

from apps.challenges.models import Challenge
from apps.challenges.services import challenge_create, submission_create
from apps.contents.services import content_create
from apps.contents.tests.helpers import image_upload
from apps.game.services import round_close, round_open, round_start_voting
from apps.juries.selectors import jury_item_list_for_juror
from apps.juries.services import vote_create


def contents_make(staff, *, ai: int = 3, real: int = 2) -> tuple[list, list]:
    ai_contents = [content_create(user=staff, image=image_upload(), origin="ai") for _ in range(ai)]
    real_contents = [content_create(user=staff, image=image_upload(), origin="real") for _ in range(real)]
    return ai_contents, real_contents


def challenge_make(staff, ai, real, *, day: date | None = None, jury_size: int | None = 5) -> Challenge:
    now = timezone.now()
    return challenge_create(
        user=staff,
        data={
            "date": day or date(2026, 12, 14),
            "title": "Dnevni izazov",
            "ai_option_ids": [c.id for c in ai],
            "real_content_ids": [c.id for c in real],
            "selection_starts_at": now - timedelta(hours=1),
            "selection_ends_at": now + timedelta(hours=1),
            "voting_ends_at": now + timedelta(hours=2),
            "jury_size": jury_size,
        },
    )


def round_to_selection(staff, ai, real, **kwargs) -> Challenge:
    challenge = challenge_make(staff, ai, real, **kwargs)
    return round_open(user=staff, challenge_id=challenge.id)


def round_to_voting(staff, picks: dict, ai, real, **kwargs) -> Challenge:
    """`picks` maps user -> AI content they pick."""
    challenge = round_to_selection(staff, ai, real, **kwargs)
    for user, content in picks.items():
        submission_create(user=user, challenge_id=challenge.id, content_id=content.id)
    return round_start_voting(user=staff, challenge_id=challenge.id)


def votes_cast(user, challenge, decisions: dict) -> None:
    """`decisions` maps content -> "accept"/"reject"; the user's own pick is skipped by the server."""
    for item in jury_item_list_for_juror(user=user, challenge_id=challenge.id):
        vote_create(user=user, challenge_id=challenge.id, item_id=item.id, decision=decisions[item.content_id])


def round_close_as(staff, challenge) -> Challenge:
    return round_close(user=staff, challenge_id=challenge.id)
