from django.db.models import BooleanField, Case, CharField, Count, Exists, F, OuterRef, Q, Subquery, Value, When
from django.db.models.lookups import GreaterThan
from django.shortcuts import get_object_or_404

from apps.challenges.db import SubqueryCount
from apps.challenges.models import Challenge
from apps.challenges.policies import player_check
from apps.challenges.selectors import challenge_get, challenge_list, submission_list
from apps.core.exceptions import ApplicationError
from apps.juries.models import JuryItem, JuryItemQuerySet, VoteQuerySet, Vote
from apps.users.models import UserQuerySet
from apps.users.selectors import user_list


def vote_list(*, user, filters: dict | None = None) -> VoteQuerySet:
    qs = Vote.objects.visible_to(user)
    if challenge_id := (filters or {}).get("challenge_id"):
        qs = qs.filter(item__challenge_id=challenge_id)
    return qs


def vote_find(*, user, item_id: int) -> Vote | None:
    return vote_list(user=user).filter(user_id=user.id, item_id=item_id).first()


def jury_item_base_list(*, user, challenge_id: int) -> JuryItemQuerySet:
    return JuryItem.objects.visible_to(user).filter(challenge_id=challenge_id)


def jury_item_list(*, user, challenge_id: int) -> JuryItemQuerySet:
    """All items of a round with `submitted_by_count` (staff, system, or revealed rounds)."""
    picks = submission_list(user=None, filters={"challenge_id": challenge_id}).filter(content_id=OuterRef("content_id"))
    return (
        jury_item_base_list(user=user, challenge_id=challenge_id)
        .select_related("content")
        .annotate(submitted_by_count=SubqueryCount(picks))
    )


def jury_item_get(*, user, item_id: int, for_update: bool = False) -> JuryItem:
    qs = JuryItem.objects.visible_to(user)
    if for_update:
        qs = qs.select_for_update()
    return get_object_or_404(qs, pk=item_id)


def jury_voter_list(*, user, challenge_id: int) -> UserQuerySet:
    """Users who voted at least once in a round, annotated with `voted` and `total` (items of the round)."""
    votes = vote_list(user=None).filter(user_id=OuterRef("pk"), item__challenge_id=challenge_id)
    items = JuryItem.objects.filter(challenge_id=challenge_id)
    return (
        user_list(user=user)
        .filter(Exists(votes))
        .annotate(voted=SubqueryCount(votes), total=SubqueryCount(items))
        .order_by("nickname")
    )


def jury_progress_get(*, user, challenge_id: int) -> dict:
    """The one definition of "judged everything": `{voted, total, done}` for `user` in a round.

    `done` is true when the round has items and the user voted on every one of them.
    """
    my_vote = vote_list(user=user).filter(user_id=user.id, item=OuterRef("pk"))
    counts = (
        jury_item_base_list(user=user, challenge_id=challenge_id)
        .annotate(mine=Exists(my_vote))
        .aggregate(total=Count("pk"), voted=Count("pk", filter=Q(mine=True)))
    )
    return {**counts, "done": counts["total"] > 0 and counts["voted"] >= counts["total"]}


def jury_item_list_for_player(*, user, challenge_id: int) -> JuryItemQuerySet:
    """Items of an open round in order, with the player's own vote. No origin."""
    player_check(user=user)
    challenge = challenge_get(user=user, challenge_id=challenge_id)
    if challenge.status != Challenge.Status.OPEN:
        raise ApplicationError("Glasanje trenutno nije otvoreno.")
    my_vote = vote_list(user=user).filter(user_id=user.id, item=OuterRef("pk")).values("decision")[:1]
    return (
        jury_item_base_list(user=user, challenge_id=challenge_id)
        .select_related("content")
        .annotate(my_vote=Subquery(my_vote))
        .order_by("position", "id")
    )


def jury_item_list_own_result(*, user, challenge_id: int) -> JuryItemQuerySet:
    """Items with the player's own vote, whether it was right (accept real, reject AI) and their own pick."""
    mine = submission_list(user=None, filters={"challenge_id": challenge_id, "user_id": user.id}).filter(
        content_id=OuterRef("content_id")
    )
    my_vote = vote_list(user=user).filter(user_id=user.id, item=OuterRef("pk")).values("decision")[:1]
    truth_matches = (Q(my_vote="accept") & Q(content__origin="real")) | (Q(my_vote="reject") & Q(content__origin="ai"))
    return (
        jury_item_base_list(user=user, challenge_id=challenge_id)
        .select_related("content")
        .annotate(my_vote=Subquery(my_vote), i_submitted=Exists(mine))
        .annotate(
            my_vote_correct=Case(
                When(my_vote__isnull=True, then=Value(None)),
                When(truth_matches, then=Value(True)),
                default=Value(False),
                output_field=BooleanField(null=True),
            )
        )
        .order_by("position", "id")
    )


def jury_own_result_counts_get(*, user, challenge_id: int) -> dict:
    """`{correct, total}` for the player's own votes in a round."""
    return jury_item_list_own_result(user=user, challenge_id=challenge_id).aggregate(
        correct=Count("pk", filter=Q(my_vote_correct=True)), total=Count("pk")
    )


def jury_item_list_reveal(*, user, challenge_id: int) -> JuryItemQuerySet:
    """Items of a revealed round with the player's own vote, correctness and pick flags."""
    challenge = challenge_get(user=user, challenge_id=challenge_id)
    if challenge.status != Challenge.Status.REVEALED:
        raise ApplicationError("Rezultati još nisu otkriveni.")
    mine = submission_list(user=None, filters={"challenge_id": challenge_id, "user_id": user.id}).filter(
        content_id=OuterRef("content_id")
    )
    my_vote = vote_list(user=user).filter(user_id=user.id, item=OuterRef("pk")).values("decision")[:1]
    decided = Q(decision__in=DECIDED)
    truth_matches = (Q(my_vote="accept") & Q(content__origin="real")) | (Q(my_vote="reject") & Q(content__origin="ai"))
    return (
        jury_item_list(user=user, challenge_id=challenge_id)
        .annotate(my_vote=Subquery(my_vote), i_submitted=Exists(mine))
        .annotate(
            my_vote_correct=Case(
                When(my_vote__isnull=True, then=Value(None)),
                When(~decided, then=Value(None)),
                When(truth_matches, then=Value(True)),
                default=Value(False),
                output_field=BooleanField(null=True),
            )
        )
        .order_by("position", "id")
    )


# The scoring rules, in one place: used by the final award (stored decisions) and by the live daily board.
VOTE_CORRECT = (Q(decision="accept") & Q(item__content__origin="real")) | (
    Q(decision="reject") & Q(item__content__origin="ai")
)
DECIDED = [JuryItem.Decision.ACCEPTED, JuryItem.Decision.REJECTED]


def jury_decision_case(*, accept, reject) -> Case:
    """The majority rule: more accepts than rejects -> accepted, more rejects -> rejected, else no majority."""
    return Case(
        When(GreaterThan(accept, reject), then=Value(JuryItem.Decision.ACCEPTED)),
        When(GreaterThan(reject, accept), then=Value(JuryItem.Decision.REJECTED)),
        default=Value(JuryItem.Decision.NO_MAJORITY),
        output_field=CharField(),
    )


def jury_correct_vote_list(*, user, challenge_id: int | None = None) -> VoteQuerySet:
    """Votes that match the truth on items with a majority (accept real, reject AI)."""
    return jury_majority_vote_list(user=user, challenge_id=challenge_id).filter(VOTE_CORRECT)


def jury_majority_vote_list(*, user, challenge_id: int | None = None) -> VoteQuerySet:
    """Votes cast on items that ended with a majority."""
    return vote_list(user=user, filters={"challenge_id": challenge_id}).filter(
        item__decision__in=DECIDED
    )


def jury_accepted_pick_list(*, user, challenge_id: int):
    """`(user_id, item_id)` pairs: submissions whose picked item was accepted."""
    items = JuryItem.objects.visible_to(user).filter(
        challenge_id=challenge_id, decision=JuryItem.Decision.ACCEPTED, content_id=OuterRef("content_id")
    )
    return (
        submission_list(user=user, filters={"challenge_id": challenge_id})
        .filter(Exists(items))
        .annotate(item_id=Subquery(items.values("pk")[:1]))
        .values_list("user_id", "item_id")
    )


def challenge_stats_list(*, user, filters: dict | None = None):
    """Challenges annotated with `submissions`, `jurors` (users who voted), `votes` counts (one query)."""
    return challenge_list(user=user, filters=filters).annotate(
        submissions_count=Count("submissions", distinct=True),
        jurors_count=Count("jury_items__votes__user", distinct=True),
        votes_count=Count("jury_items__votes", distinct=True),
    )


def challenge_stats_get(*, user, challenge_id: int):
    return get_object_or_404(challenge_stats_list(user=user), pk=challenge_id)


def jury_live_item_list(*, user, challenge_id: int) -> JuryItemQuerySet:
    """Items of a round with the majority decided from the votes cast so far (`live_decision`).

    Same rule as the tally (`jury_decision_case`); nothing is stored.
    """
    votes = vote_list(user=user).filter(item=OuterRef("pk"))
    return (
        jury_item_base_list(user=user, challenge_id=challenge_id)
        .annotate(
            live_accept=SubqueryCount(votes.filter(decision="accept")),
            live_reject=SubqueryCount(votes.filter(decision="reject")),
        )
        .annotate(live_decision=jury_decision_case(accept=F("live_accept"), reject=F("live_reject")))
    )


def jury_live_correct_vote_list(*, user, challenge_id: int) -> VoteQuerySet:
    """Votes that are right on items that have a majority right now (the live `jury_correct_vote_list`)."""
    decided = jury_live_item_list(user=user, challenge_id=challenge_id).filter(live_decision__in=DECIDED)
    return vote_list(user=user, filters={"challenge_id": challenge_id}).filter(
        VOTE_CORRECT, item_id__in=decided.values("pk")
    )


def jury_live_accepted_content_list(*, user, challenge_id: int):
    """Content ids of items that are accepted right now (a pick of one of them scores)."""
    return (
        jury_live_item_list(user=user, challenge_id=challenge_id)
        .filter(live_decision=JuryItem.Decision.ACCEPTED)
        .values("content_id")
    )


def jury_finished_user_list(*, user, challenge_id: int) -> UserQuerySet:
    """Users who judged every item (`jury_progress_get` for a set of users) and picked an image."""
    picks = submission_list(user=None, filters={"challenge_id": challenge_id}).filter(user_id=OuterRef("pk"))
    return jury_voter_list(user=user, challenge_id=challenge_id).filter(voted__gte=F("total")).filter(Exists(picks))
