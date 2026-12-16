import random
from datetime import date, timedelta

from django.db import transaction
from django.http import Http404
from django.utils import timezone

from apps.challenges.day import day_bounds
from apps.challenges.models import Challenge, Submission
from apps.challenges.policies import player_check
from apps.challenges.selectors import (
    challenge_draft_gap_list,
    challenge_due_list,
    challenge_get,
    challenge_jury_content_list,
    challenge_option_list,
    challenge_real_content_list,
    challenge_upcoming_list,
)
from apps.challenges.services import (
    challenge_create,
    challenge_draft_delete_many,
    challenge_status_advance,
    challenge_update,
    submission_create,
)
from apps.contents.services import content_day_pick, content_pool_lock, content_remove_all
from apps.core.exceptions import ApplicationError
from apps.game.policies import manage_check
from apps.game.selectors import challenge_draft_unplayed_list
from apps.game.schedule import DAILY_AI, DAILY_REAL
from apps.juries.selectors import jury_progress_get
from apps.juries.services import jury_items_create, jury_items_tally
from apps.scores.services import score_round_award

MIN_AI_OPTIONS = 2
MIN_REAL_CONTENTS = 1
PREPARE_DAYS = 2  # today and tomorrow, so the admin can still look at tomorrow's draft and change it


@transaction.atomic
def round_open(*, user, challenge_id: int) -> Challenge:
    """draft -> open: add the missing jury items (all AI options plus all real contents, shuffled).

    Safe on a round that already has items and votes (a re-opened round after the iteration 4 migration).
    """
    manage_check(user=user)
    content_pool_lock(user=user)  # lock order everywhere: the pool first, then challenge rows (else it can deadlock)
    challenge = challenge_get(user=user, challenge_id=challenge_id, for_update=True)
    if challenge.status != Challenge.Status.DRAFT:
        raise ApplicationError("Izazov nije u izradi.")
    if challenge_option_list(user=None, challenge_id=challenge.id).count() < MIN_AI_OPTIONS:
        raise ApplicationError(f"Izazov treba barem {MIN_AI_OPTIONS} AI slike.")
    if challenge_real_content_list(user=None, challenge_id=challenge.id).count() < MIN_REAL_CONTENTS:
        raise ApplicationError(f"Izazov treba barem {MIN_REAL_CONTENTS} pravu sliku.")
    content_ids = list(challenge_jury_content_list(user=None, challenge_id=challenge.id).values_list("id", flat=True))
    random.shuffle(content_ids)
    jury_items_create(user=user, challenge_id=challenge.id, content_ids=content_ids)
    return challenge_status_advance(user=user, challenge_id=challenge.id, to_status=Challenge.Status.OPEN)


@transaction.atomic
def round_close(*, user, challenge_id: int) -> Challenge:
    """open -> revealed: tally, decide, award points. Closing a revealed round is a no-op.

    Votes of players who did not finish still count.
    """
    manage_check(user=user)
    challenge = challenge_get(user=user, challenge_id=challenge_id, for_update=True)
    if challenge.status == Challenge.Status.REVEALED:
        return challenge
    if challenge.status != Challenge.Status.OPEN:
        raise ApplicationError("Izazov nije otvoren.")
    jury_items_tally(user=user, challenge_id=challenge.id)
    score_round_award(user=user, challenge_id=challenge.id)
    return challenge_status_advance(user=user, challenge_id=challenge.id, to_status=Challenge.Status.REVEALED)


@transaction.atomic
def pick_submit(*, user, challenge_id: int, content_id: int) -> Submission:
    """A player picks the AI image most likely to fool the others, after judging every image."""
    player_check(user=user)
    challenge = challenge_get(user=user, challenge_id=challenge_id, for_update=True)  # the challenge lock
    if not jury_progress_get(user=user, challenge_id=challenge.id)["done"]:
        raise ApplicationError("Najprije ocijeni sve slike.")
    return submission_create(user=user, challenge_id=challenge.id, content_id=content_id)


@transaction.atomic
def round_prepare_day(*, user, day: date) -> Challenge | None:
    """Create the draft for `day` from the image cycles; every player gets this same set.

    Returns None when the day already has a challenge or there are too few images (no flag is changed then).
    """
    manage_check(user=user)
    content_pool_lock(user=user)  # first, so that a parallel run waits here and then finds the day already prepared
    if challenge_upcoming_list(user=user, first=day, last=day).exists():
        return None
    picked = content_day_pick(user=user, day=day, ai_count=DAILY_AI, real_count=DAILY_REAL)
    if picked is None:
        return None
    ai_ids, real_ids = picked
    opens_at, closes_at = day_bounds(day=day)
    return challenge_create(
        user=user,
        data={
            "date": day,
            "title": f"Dnevni izazov {day:%d.%m.%Y.}",
            "ai_option_ids": ai_ids,
            "real_content_ids": real_ids,
            "opens_at": opens_at,
            "closes_at": closes_at,
        },
    )


@transaction.atomic
def content_pool_clear(*, user) -> dict:
    """Going live: remove every image and delete the drafts nobody has touched, in one transaction.

    Open and revealed rounds stay as they are. Same lock order as the scheduler: the pool, then challenge rows.
    Returns `{removed, drafts_deleted}`.
    """
    manage_check(user=user)
    content_pool_lock(user=user)
    ids = list(challenge_draft_unplayed_list(user=user).values_list("id", flat=True))
    drafts_deleted = challenge_draft_delete_many(user=user, challenge_ids=ids)
    return {"removed": content_remove_all(user=user), "drafts_deleted": drafts_deleted}


@transaction.atomic
def round_draft_top_up(*, user, challenge_id: int) -> Challenge | None:
    """Replace the removed images of a draft with images from the cycle (PLAN section 12).

    Only removed images are replaced, and only up to the daily size, so a draft built with fewer images on purpose
    keeps them. Returns None, with no change, when the draft has no gap or the pool cannot fill it.
    """
    manage_check(user=user)
    content_pool_lock(user=user)
    challenge = challenge_get(user=user, challenge_id=challenge_id, for_update=True)
    gap = challenge_draft_gap_list(user=user).filter(pk=challenge.id).first()
    if challenge.status != Challenge.Status.DRAFT or gap is None:
        return None
    need_ai = min(gap.removed_ai, max(0, DAILY_AI - gap.alive_ai))
    need_real = min(gap.removed_real, max(0, DAILY_REAL - gap.alive_real))
    alive_ai = list(challenge_option_list(user=user, challenge_id=challenge.id).values_list("id", flat=True))
    alive_real = list(challenge_real_content_list(user=user, challenge_id=challenge.id).values_list("id", flat=True))
    picked = (
        content_day_pick(
            user=user, day=challenge.date, ai_count=need_ai, real_count=need_real, exclude_ids=[*alive_ai, *alive_real]
        )
        if need_ai or need_real
        else ([], [])
    )
    if picked is None:
        return None
    data = {}
    if gap.removed_ai:
        data["ai_option_ids"] = [*alive_ai, *picked[0]]
    if gap.removed_real:
        data["real_content_ids"] = [*alive_real, *picked[1]]
    return challenge_update(user=user, challenge_id=challenge.id, data=data)


def round_advance_due(*, user) -> list[str]:
    """Prepare today's and tomorrow's round, close open rounds past their end and open drafts past their start.
    Returns what was done (and skipped)."""
    manage_check(user=user)
    done: list[str] = []
    for offset in range(PREPARE_DAYS):
        prepared = round_prepare_day(user=user, day=timezone.localdate() + timedelta(days=offset))
        if prepared is not None:
            done.append(f"Izazov {prepared.id} ({prepared.date}): pripremljen iz zalihe slika")
    for gap in challenge_draft_gap_list(user=user):  # drafts that lost images get new ones before they open
        try:
            topped = round_draft_top_up(user=user, challenge_id=gap.id)
        except Http404:  # an admin deleted this draft (remove all) after we listed it
            continue
        if topped is not None:
            done.append(f"Izazov {topped.id} ({topped.date}): uklonjene slike zamijenjene iz zalihe")
    skipped: set[int] = set()
    for _ in range(2):  # a draft whose whole day is already over is opened first and closed in the second pass
        for challenge in challenge_due_list(user=user, now=timezone.now()):
            label = f"Izazov {challenge.id} ({challenge.date})"
            if challenge.status == Challenge.Status.DRAFT:
                if challenge.id in skipped:
                    continue
                try:
                    round_open(user=user, challenge_id=challenge.id)
                except Http404:  # deleted by "remove all" after we listed it
                    skipped.add(challenge.id)
                    continue
                except ApplicationError as exc:
                    skipped.add(challenge.id)
                    if challenge_get(user=user, challenge_id=challenge.id).status == Challenge.Status.DRAFT:
                        done.append(f"{label}: preskočeno, nije moguće otvoriti ({exc.message})")
                    continue  # else a parallel run opened it first: nothing to report
                done.append(f"{label}: izrada -> otvoreno")
            else:
                round_close(user=user, challenge_id=challenge.id)
                done.append(f"{label}: otvoreno -> otkriveno")
    return done
