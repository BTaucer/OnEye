from django.db.models import Case, Exists, F, FloatField, OuterRef, Q, Subquery, Sum, Value, When, Window
from django.db.models.functions import Cast, Coalesce, Rank
from django.shortcuts import get_object_or_404

from apps.challenges.db import SubqueryCount
from apps.challenges.selectors import challenge_list, submission_list
from apps.juries.models import JuryMember
from apps.juries.selectors import jury_correct_vote_list, jury_majority_vote_list
from apps.scores.models import ScoreEntry, ScoreEntryQuerySet
from apps.users.models import UserQuerySet
from apps.users.selectors import user_get, user_list


def score_entry_list(*, user, filters: dict | None = None) -> ScoreEntryQuerySet:
    filters = filters or {}
    qs = ScoreEntry.objects.visible_to(user)
    if challenge_id := filters.get("challenge_id"):
        qs = qs.filter(challenge_id=challenge_id)
    if user_id := filters.get("user_id"):
        qs = qs.filter(user_id=user_id)
    return qs


def score_stats_list(*, user) -> UserQuerySet:
    """Users annotated with `points`, `challenges_played`, `jury_accuracy` (0-1 or None), `fooled_count`."""
    entries = score_entry_list(user=None).filter(user=OuterRef("pk"))
    points = entries.order_by().values("user").annotate(total=Sum("points")).values("total")
    played = (
        challenge_list(user=None, filters={"status": "revealed"})
        .filter(
            Exists(submission_list(user=None).filter(challenge_id=OuterRef("pk"), user_id=OuterRef(OuterRef("pk"))))
            | Exists(JuryMember.objects.filter(challenge_id=OuterRef("pk"), user_id=OuterRef(OuterRef("pk"))))
        )
        .order_by()
    )
    return (
        user_list(user=user)
        .annotate(
            points=Coalesce(Subquery(points), Value(0)),
            challenges_played=SubqueryCount(played),
            fooled_count=SubqueryCount(entries.filter(role=ScoreEntry.Role.PLAYER)),
            majority_votes=SubqueryCount(jury_majority_vote_list(user=None).filter(user=OuterRef("pk"))),
            correct_votes=SubqueryCount(jury_correct_vote_list(user=None).filter(user=OuterRef("pk"))),
        )
        .annotate(
            jury_accuracy=Case(
                When(
                    majority_votes__gt=0,
                    then=Cast(F("correct_votes"), FloatField()) / Cast(F("majority_votes"), FloatField()),
                ),
                default=Value(None),
                output_field=FloatField(null=True),
            )
        )
    )


def _population(*, user) -> UserQuerySet:
    return score_stats_list(user=user).filter(is_active=True, is_staff=False).filter(Q(challenges_played__gt=0) | ~Q(points=0))


def score_leaderboard_list():
    """Public leaderboard (nicknames and tallies only), so it uses the system scope on purpose.

    Ties share a rank (`Rank`: 1, 2, 2, 4).
    """
    return (
        _population(user=None)
        .annotate(rank=Window(Rank(), order_by=F("points").desc()))
        .order_by("-points", "nickname")
    )


def score_my_stats_get(*, user) -> dict:
    me = score_stats_list(user=user).get(pk=user.pk)
    in_population = not me.is_staff and (me.challenges_played > 0 or me.points != 0)
    rank = _population(user=None).filter(points__gt=me.points).count() + 1 if in_population else None
    return {
        "total_points": me.points,
        "rank": rank,
        "challenges_played": me.challenges_played,
        "jury_accuracy": me.jury_accuracy,
        "fooled_count": me.fooled_count,
    }


def score_user_stats_get(*, user, user_id: int) -> dict:
    target = user_get(user=user, user_id=user_id)
    stats = get_object_or_404(score_stats_list(user=user), pk=target.pk)
    return {"points": stats.points, "challenges_played": stats.challenges_played}


def score_history_list(*, user):
    """Revealed rounds, newest first, with the user's own points in each."""
    mine = score_entry_list(user=user, filters={"user_id": user.id}).filter(challenge=OuterRef("pk"))
    my_points = mine.order_by().values("challenge").annotate(total=Sum("points")).values("total")
    return challenge_list(user=user, filters={"status": "revealed"}).annotate(
        my_points=Coalesce(Subquery(my_points), Value(0))
    )


def score_round_points_get(*, user, challenge_id: int) -> dict:
    sums = score_entry_list(user=user, filters={"challenge_id": challenge_id, "user_id": user.id}).aggregate(
        player=Coalesce(Sum("points", filter=Q(role=ScoreEntry.Role.PLAYER)), 0),
        juror=Coalesce(Sum("points", filter=Q(role=ScoreEntry.Role.JUROR)), 0),
        total=Coalesce(Sum("points"), 0),
    )
    return sums
