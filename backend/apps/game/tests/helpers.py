from datetime import date, timedelta

from django.utils import timezone

from apps.challenges.models import Challenge
from apps.challenges.services import challenge_create
from apps.contents.services import content_create
from apps.contents.tests.helpers import image_upload
from apps.game.services import pick_submit, round_close, round_open
from apps.juries.selectors import jury_item_list_for_player
from apps.juries.services import vote_create


def contents_make(staff, *, ai: int = 3, real: int = 2) -> tuple[list, list]:
    ai_contents = [content_create(user=staff, image=image_upload(), origin="ai") for _ in range(ai)]
    real_contents = [content_create(user=staff, image=image_upload(), origin="real") for _ in range(real)]
    return ai_contents, real_contents


def challenge_make(staff, ai, real, *, day: date | None = None) -> Challenge:
    """A draft that is open for play around `now` (it opened an hour ago and closes in two hours)."""
    now = timezone.now()
    return challenge_create(
        user=staff,
        data={
            "date": day or date(2026, 12, 14),
            "title": "Dnevni izazov",
            "ai_option_ids": [c.id for c in ai],
            "real_content_ids": [c.id for c in real],
            "opens_at": now - timedelta(hours=1),
            "closes_at": now + timedelta(hours=2),
        },
    )


def round_to_open(staff, ai, real, **kwargs) -> Challenge:
    challenge = challenge_make(staff, ai, real, **kwargs)
    return round_open(user=staff, challenge_id=challenge.id)


def votes_cast(user, challenge, decisions: dict) -> None:
    """`decisions` maps content -> "accept"/"reject"; the user judges every image of the round."""
    for item in jury_item_list_for_player(user=user, challenge_id=challenge.id):
        vote_create(user=user, challenge_id=challenge.id, item_id=item.id, decision=decisions[item.content_id])


def play(user, challenge, decisions: dict, pick) -> None:
    """Judge every image, then pick `pick` (an AI content) like a player would."""
    votes_cast(user, challenge, decisions)
    pick_submit(user=user, challenge_id=challenge.id, content_id=pick.id)


def round_played(staff, picks: dict, ai, real, *, accept: set | None = None, **kwargs) -> Challenge:
    """An open round in which each user in `picks` (user -> AI content) judged everything and picked.

    Votes: accept the contents in `accept` (default: the real ones), reject the rest.
    """
    challenge = round_to_open(staff, ai, real, **kwargs)
    accepted = {c.id for c in real} if accept is None else {c.id for c in accept}
    decisions = {c.id: "accept" if c.id in accepted else "reject" for c in [*ai, *real]}
    for user, content in picks.items():
        play(user, challenge, decisions, content)
    return challenge


def round_close_as(staff, challenge) -> Challenge:
    return round_close(user=staff, challenge_id=challenge.id)
