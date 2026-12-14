from django.db import transaction

from apps.challenges.selectors import challenge_get
from apps.core.exceptions import ApplicationError
from apps.juries.selectors import jury_accepted_pick_list, jury_correct_vote_list
from apps.scores.models import ScoreEntry
from apps.scores.policies import manage_check
from apps.users.selectors import user_get


@transaction.atomic
def score_round_award(*, user, challenge_id: int) -> int:
    """Write the ledger for a tallied round. Idempotent: the DB unique constraint skips repeats.

    Player +1 per own pick whose item was accepted; juror +1 per correct vote on a majority item.
    Returns the number of entries it tried to write.
    """
    manage_check(user=user)
    challenge = challenge_get(user=user, challenge_id=challenge_id, for_update=True)
    picks = jury_accepted_pick_list(user=user, challenge_id=challenge.id)
    votes = jury_correct_vote_list(user=user, challenge_id=challenge.id).values_list("user_id", "item_id")
    entries = [
        ScoreEntry(user_id=user_id, challenge=challenge, role=ScoreEntry.Role.PLAYER, points=1, item_id=item_id)
        for user_id, item_id in picks
    ] + [
        ScoreEntry(user_id=user_id, challenge=challenge, role=ScoreEntry.Role.JUROR, points=1, item_id=item_id)
        for user_id, item_id in votes
    ]
    ScoreEntry.objects.bulk_create(entries, ignore_conflicts=True)
    return len(entries)


@transaction.atomic
def score_adjust(*, user, user_id: int, challenge_id: int, points: int, reason: str) -> ScoreEntry:
    manage_check(user=user)
    reason = reason.strip()
    if not reason:
        raise ApplicationError("Razlog je obavezan.")
    if points == 0:
        raise ApplicationError("Bodovi ne smiju biti 0.")
    target = user_get(user=user, user_id=user_id)
    challenge = challenge_get(user=user, challenge_id=challenge_id)
    entry = ScoreEntry(
        user=target, challenge=challenge, role=ScoreEntry.Role.ADJUSTMENT, points=points, reason=reason, created_by=user
    )
    entry.full_clean()
    entry.save()
    return entry
