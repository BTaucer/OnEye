import math
import random
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from apps.challenges.models import Challenge
from apps.challenges.selectors import (
    challenge_due_list,
    challenge_get,
    challenge_jury_content_list,
    challenge_option_list,
    challenge_real_content_list,
)
from apps.challenges.services import challenge_status_advance
from apps.core.exceptions import ApplicationError
from apps.game.policies import manage_check
from apps.juries.selectors import jury_candidate_list
from apps.juries.services import jury_items_create, jury_items_tally, jury_members_create
from apps.scores.services import score_round_award

MIN_AI_OPTIONS = 2
MIN_REAL_CONTENTS = 1
JURY_SEEN_DAYS = 3
MIN_AUTO_JURY = 3


def _jury_size(challenge: Challenge, candidate_count: int) -> int:
    """`jury_size` if set, else max(3, ceil(candidates / 2)); never more than the candidates."""
    size = challenge.jury_size or max(MIN_AUTO_JURY, math.ceil(candidate_count / 2))
    return min(size, candidate_count)


@transaction.atomic
def round_open(*, user, challenge_id: int) -> Challenge:
    """draft -> selection."""
    manage_check(user=user)
    challenge = challenge_get(user=user, challenge_id=challenge_id, for_update=True)
    if challenge.status != Challenge.Status.DRAFT:
        raise ApplicationError("Izazov nije u izradi.")
    if challenge_option_list(user=None, challenge_id=challenge.id).count() < MIN_AI_OPTIONS:
        raise ApplicationError(f"Izazov treba barem {MIN_AI_OPTIONS} AI slike.")
    if challenge_real_content_list(user=None, challenge_id=challenge.id).count() < MIN_REAL_CONTENTS:
        raise ApplicationError(f"Izazov treba barem {MIN_REAL_CONTENTS} pravu sliku.")
    return challenge_status_advance(user=user, challenge_id=challenge.id, to_status=Challenge.Status.SELECTION)


@transaction.atomic
def round_start_voting(*, user, challenge_id: int) -> Challenge:
    """selection -> voting: build the shuffled jury items and sample the jury."""
    manage_check(user=user)
    challenge = challenge_get(user=user, challenge_id=challenge_id, for_update=True)
    if challenge.status != Challenge.Status.SELECTION:
        raise ApplicationError("Izazov nije u fazi odabira.")

    content_ids = list(challenge_jury_content_list(user=None, challenge_id=challenge.id).values_list("id", flat=True))
    random.shuffle(content_ids)
    jury_items_create(user=user, challenge_id=challenge.id, content_ids=content_ids)

    seen_since = timezone.now() - timedelta(days=JURY_SEEN_DAYS)
    candidates = jury_candidate_list(user=None, challenge_id=challenge.id, seen_since=seen_since)
    juror_ids = list(
        candidates.order_by("past_turns", "?").values_list("id", flat=True)[: _jury_size(challenge, candidates.count())]
    )
    jury_members_create(user=user, challenge_id=challenge.id, user_ids=juror_ids)

    return challenge_status_advance(user=user, challenge_id=challenge.id, to_status=Challenge.Status.VOTING)


@transaction.atomic
def round_close(*, user, challenge_id: int) -> Challenge:
    """voting -> revealed: tally, decide, award points. Closing a revealed round is a no-op."""
    manage_check(user=user)
    challenge = challenge_get(user=user, challenge_id=challenge_id, for_update=True)
    if challenge.status == Challenge.Status.REVEALED:
        return challenge
    if challenge.status != Challenge.Status.VOTING:
        raise ApplicationError("Izazov nije u fazi glasanja.")
    jury_items_tally(user=user, challenge_id=challenge.id)
    score_round_award(user=user, challenge_id=challenge.id)
    return challenge_status_advance(user=user, challenge_id=challenge.id, to_status=Challenge.Status.REVEALED)


def round_advance_due(*, user) -> list[str]:
    """Open due drafts and advance every challenge whose phase ended. Returns what was done (and skipped)."""
    manage_check(user=user)
    done: list[str] = []
    skipped: set[int] = set()
    for _ in range(3):  # a missed window may need draft -> selection -> voting -> revealed in one run
        for challenge in challenge_due_list(user=user, now=timezone.now()):
            label = f"Izazov {challenge.id} ({challenge.date})"
            if challenge.status == Challenge.Status.DRAFT:
                if challenge.id in skipped:
                    continue
                try:
                    round_open(user=user, challenge_id=challenge.id)
                except ApplicationError as exc:
                    skipped.add(challenge.id)
                    done.append(f"{label}: preskočeno, nije moguće otvoriti ({exc.message})")
                    continue
                done.append(f"{label}: izrada -> odabir")
            elif challenge.status == Challenge.Status.SELECTION:
                round_start_voting(user=user, challenge_id=challenge.id)
                done.append(f"{label}: odabir -> glasanje")
            else:
                round_close(user=user, challenge_id=challenge.id)
                done.append(f"{label}: glasanje -> otkriveno")
    return done
