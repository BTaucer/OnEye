from datetime import datetime

from django.core.exceptions import PermissionDenied
from django.db.models import BooleanField, Case, Count, Exists, F, OuterRef, Q, Subquery, Value, When
from django.shortcuts import get_object_or_404

from apps.challenges.db import SubqueryCount
from apps.challenges.models import Challenge
from apps.challenges.policies import player_check
from apps.challenges.selectors import challenge_get, challenge_list, submission_list
from apps.core.exceptions import ApplicationError
from apps.juries.models import JuryItem, JuryItemQuerySet, JuryMember, JuryMemberQuerySet, Vote, VoteQuerySet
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


def jury_member_list(*, user, challenge_id: int) -> JuryMemberQuerySet:
    """Jurors of a round, annotated with `voted` and `total` (items that are not their own picks)."""
    own_pick = submission_list(user=None, filters={"challenge_id": challenge_id}).filter(
        user_id=OuterRef(OuterRef("user_id")), content_id=OuterRef("content_id")
    )
    votes = vote_list(user=None).filter(user_id=OuterRef("user_id"), item__challenge_id=challenge_id)
    items = JuryItem.objects.filter(challenge_id=challenge_id).filter(~Exists(own_pick))
    return (
        JuryMember.objects.visible_to(user)
        .filter(challenge_id=challenge_id)
        .select_related("user")
        .annotate(voted=SubqueryCount(votes), total=SubqueryCount(items))
    )


def jury_member_stats_list(*, user, challenge_id: int) -> JuryMemberQuerySet:
    return jury_member_list(user=user, challenge_id=challenge_id).order_by("user__nickname")


def jury_member_exists(*, user, challenge_id: int) -> bool:
    return JuryMember.objects.visible_to(user).filter(challenge_id=challenge_id, user_id=user.id).exists()


def jury_progress_get(*, user, challenge_id: int) -> dict | None:
    member = jury_member_list(user=user, challenge_id=challenge_id).filter(user_id=user.id).first()
    return None if member is None else {"voted": member.voted, "total": member.total}


def jury_item_list_for_juror(*, user, challenge_id: int) -> JuryItemQuerySet:
    """Items a juror still sees: voting round, own picks excluded, ordered by position. No origin."""
    player_check(user=user)
    challenge = challenge_get(user=user, challenge_id=challenge_id)
    if challenge.status != Challenge.Status.VOTING:
        raise ApplicationError("Glasanje trenutno nije otvoreno.")
    if not jury_member_exists(user=user, challenge_id=challenge_id):
        raise PermissionDenied("Niste u poroti ovog izazova.")
    own_pick = submission_list(user=None, filters={"challenge_id": challenge_id, "user_id": user.id}).filter(
        content_id=OuterRef("content_id")
    )
    my_vote = vote_list(user=user).filter(user_id=user.id, item=OuterRef("pk")).values("decision")[:1]
    return (
        JuryItem.objects.visible_to(user)
        .filter(challenge_id=challenge_id)
        .filter(~Exists(own_pick))
        .select_related("content")
        .annotate(my_vote=Subquery(my_vote))
        .order_by("position", "id")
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
    decided = Q(decision__in=[JuryItem.Decision.ACCEPTED, JuryItem.Decision.REJECTED])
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


def jury_candidate_list(*, user, challenge_id: int, seen_since: datetime) -> UserQuerySet:
    """Active, consented, non-staff users who submitted in the round or were seen since `seen_since`.

    Annotated with `past_turns` (jury memberships so far) for rotation.
    """
    submitted = submission_list(user=None, filters={"challenge_id": challenge_id}).filter(user_id=OuterRef("pk"))
    turns = JuryMember.objects.filter(user_id=OuterRef("pk"))
    return (
        user_list(user=user)
        .filter(is_active=True, is_staff=False, consented_at__isnull=False)
        .filter(Q(last_seen_at__gte=seen_since) | Exists(submitted))
        .annotate(past_turns=SubqueryCount(turns))
    )


def jury_correct_vote_list(*, user, challenge_id: int | None = None) -> VoteQuerySet:
    """Votes that match the truth on items with a majority (accept real, reject AI)."""
    correct = (Q(decision="accept") & Q(item__content__origin="real")) | (
        Q(decision="reject") & Q(item__content__origin="ai")
    )
    return jury_majority_vote_list(user=user, challenge_id=challenge_id).filter(correct)


def jury_majority_vote_list(*, user, challenge_id: int | None = None) -> VoteQuerySet:
    """Votes cast on items that ended with a majority."""
    return vote_list(user=user, filters={"challenge_id": challenge_id}).filter(
        item__decision__in=[JuryItem.Decision.ACCEPTED, JuryItem.Decision.REJECTED]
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
    """Challenges annotated with `submissions`, `jurors`, `votes` counts (one query)."""
    return challenge_list(user=user, filters=filters).annotate(
        submissions_count=Count("submissions", distinct=True),
        jurors_count=Count("jury_members", distinct=True),
        votes_count=Count("jury_items__votes", distinct=True),
    )


def challenge_stats_get(*, user, challenge_id: int):
    return get_object_or_404(challenge_stats_list(user=user), pk=challenge_id)
