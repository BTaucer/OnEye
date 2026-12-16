from django.db import IntegrityError, transaction
from django.db.models import F, Max, OuterRef
from django.utils import timezone

from apps.analytics.services import activity_event_record
from apps.challenges.db import SubqueryCount
from apps.challenges.models import Challenge
from apps.challenges.policies import player_check
from apps.challenges.selectors import challenge_get
from apps.contents.services import report_create
from apps.core.exceptions import ApplicationError
from apps.juries.models import JuryItem, Vote
from apps.juries.policies import manage_check
from apps.juries.selectors import jury_decision_case, jury_item_base_list, jury_item_get, vote_find, vote_list


@transaction.atomic
def jury_items_create(*, user, challenge_id: int, content_ids: list[int]) -> list[JuryItem]:
    """Add an item for each content that has none yet; `content_ids` order becomes the position order.

    Idempotent: existing items (and their votes) are kept, new ones are placed after the existing ones.
    """
    manage_check(user=user)
    challenge = challenge_get(user=user, challenge_id=challenge_id, for_update=True)
    existing = jury_item_base_list(user=user, challenge_id=challenge.id)
    have = set(existing.values_list("content_id", flat=True))
    last = existing.aggregate(last=Max("position"))["last"] or 0
    missing = [content_id for content_id in dict.fromkeys(content_ids) if content_id not in have]
    items = [
        JuryItem(challenge=challenge, content_id=content_id, position=position)
        for position, content_id in enumerate(missing, start=last + 1)
    ]
    return JuryItem.objects.bulk_create(items)


@transaction.atomic
def vote_create(*, user, challenge_id: int, item_id: int, decision: str, confidence: int | None = None) -> Vote:
    player_check(user=user)
    challenge = challenge_get(user=user, challenge_id=challenge_id, for_update=True)
    if challenge.status != Challenge.Status.OPEN or timezone.now() >= challenge.closes_at:
        raise ApplicationError("Glasanje trenutno nije otvoreno.")
    item = jury_item_get(user=user, item_id=item_id, for_update=True)
    if item.challenge_id != challenge.id:
        raise ApplicationError("Stavka ne pripada ovom izazovu.")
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
    """A player reports an item; the content id is resolved here and never sent to the client."""
    player_check(user=user)
    challenge = challenge_get(user=user, challenge_id=challenge_id)
    if challenge.status != Challenge.Status.OPEN:
        raise ApplicationError("Glasanje trenutno nije otvoreno.")
    item = jury_item_get(user=user, item_id=item_id)
    if item.challenge_id != challenge.id:
        raise ApplicationError("Stavka ne pripada ovom izazovu.")
    return report_create(user=user, content_id=item.content_id, reason=reason, challenge_id=challenge.id)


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
        decision=jury_decision_case(accept=F("accept_count"), reject=F("reject_count"))
    )
