from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.db.models import Case, F, OuterRef, Value, When
from django.utils import timezone

from apps.analytics.services import activity_event_record
from apps.challenges.db import SubqueryCount
from apps.challenges.models import Challenge
from apps.challenges.policies import player_check
from apps.challenges.selectors import challenge_get, submission_find
from apps.contents.services import report_create
from apps.core.exceptions import ApplicationError
from apps.juries.models import JuryItem, JuryMember, Vote
from apps.juries.policies import manage_check
from apps.juries.selectors import jury_item_base_list, jury_item_get, jury_member_exists, vote_find, vote_list


@transaction.atomic
def jury_items_create(*, user, challenge_id: int, content_ids: list[int]) -> list[JuryItem]:
    """Create one item per content; `content_ids` order becomes the (already shuffled) position."""
    manage_check(user=user)
    challenge = challenge_get(user=user, challenge_id=challenge_id, for_update=True)
    items = [
        JuryItem(challenge=challenge, content_id=content_id, position=position)
        for position, content_id in enumerate(content_ids, start=1)
    ]
    return JuryItem.objects.bulk_create(items)


@transaction.atomic
def jury_members_create(*, user, challenge_id: int, user_ids: list[int]) -> list[JuryMember]:
    manage_check(user=user)
    challenge = challenge_get(user=user, challenge_id=challenge_id, for_update=True)
    members = [JuryMember(challenge=challenge, user_id=user_id) for user_id in user_ids]
    return JuryMember.objects.bulk_create(members)


@transaction.atomic
def vote_create(*, user, challenge_id: int, item_id: int, decision: str, confidence: int | None = None) -> Vote:
    player_check(user=user)
    challenge = challenge_get(user=user, challenge_id=challenge_id, for_update=True)
    if challenge.status != Challenge.Status.VOTING or timezone.now() >= challenge.voting_ends_at:
        raise ApplicationError("Glasanje trenutno nije otvoreno.")
    if not jury_member_exists(user=user, challenge_id=challenge.id):
        raise PermissionDenied("Niste u poroti ovog izazova.")
    item = jury_item_get(user=user, item_id=item_id, for_update=True)
    if item.challenge_id != challenge.id:
        raise ApplicationError("Stavka ne pripada ovom izazovu.")
    if _own_pick(user=user, challenge_id=challenge.id, content_id=item.content_id):
        raise ApplicationError("Ne možete glasati o slici koju ste sami odabrali.")
    if vote_find(user=user, item_id=item.id):
        raise ApplicationError("Već ste glasali o ovoj slici.")

    vote = Vote(user=user, item=item, decision=decision, confidence=confidence)
    try:
        with transaction.atomic():
            vote.full_clean(validate_constraints=False)
            vote.save()
    except IntegrityError as exc:
        raise ApplicationError("Već ste glasali o ovoj slici.") from exc
    activity_event_record(user=user, event="vote", challenge_id=challenge.id)
    return vote


@transaction.atomic
def jury_item_report(*, user, challenge_id: int, item_id: int, reason: str):
    """A juror reports an item; the content id is resolved here and never sent to the client."""
    player_check(user=user)
    challenge = challenge_get(user=user, challenge_id=challenge_id)
    if challenge.status != Challenge.Status.VOTING:
        raise ApplicationError("Glasanje trenutno nije otvoreno.")
    if not jury_member_exists(user=user, challenge_id=challenge.id):
        raise PermissionDenied("Niste u poroti ovog izazova.")
    item = jury_item_get(user=user, item_id=item_id)
    if item.challenge_id != challenge.id:
        raise ApplicationError("Stavka ne pripada ovom izazovu.")
    return report_create(user=user, content_id=item.content_id, reason=reason, challenge_id=challenge.id)


def _own_pick(*, user, challenge_id: int, content_id: int) -> bool:
    pick = submission_find(user=user, challenge_id=challenge_id, user_id=user.id)
    return pick is not None and pick.content_id == content_id


@transaction.atomic
def jury_items_tally(*, user, challenge_id: int) -> None:
    """Store vote counts and the majority decision on every item. Safe to re-run."""
    manage_check(user=user)
    challenge_get(user=user, challenge_id=challenge_id, for_update=True)
    votes = vote_list(user=user).filter(item=OuterRef("pk"))
    items = jury_item_base_list(user=user, challenge_id=challenge_id)
    items.update(
        accept_count=SubqueryCount(votes.filter(decision=Vote.Decision.ACCEPT)),
        reject_count=SubqueryCount(votes.filter(decision=Vote.Decision.REJECT)),
    )
    items.update(
        decision=Case(
            When(accept_count__gt=F("reject_count"), then=Value(JuryItem.Decision.ACCEPTED)),
            When(reject_count__gt=F("accept_count"), then=Value(JuryItem.Decision.REJECTED)),
            default=Value(JuryItem.Decision.NO_MAJORITY),
        )
    )
