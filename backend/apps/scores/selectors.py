from datetime import date, timedelta

from django.db.models import Case, Exists, F, FloatField, OuterRef, Q, Subquery, Sum, Value, When, Window
from django.db.models.functions import Cast, Coalesce, Rank
from django.shortcuts import get_object_or_404
from django.utils import timezone

from apps.challenges.db import SubqueryCount
from apps.challenges.selectors import challenge_list, submission_list
from apps.juries.selectors import (
    jury_correct_vote_list,
    jury_finished_user_list,
    jury_live_accepted_content_list,
    jury_live_correct_vote_list,
    jury_majority_vote_list,
    vote_list,
)
from apps.scores.models import ScoreEntry, ScoreEntryQuerySet
from apps.users.models import UserQuerySet
from apps.users.selectors import user_get, user_list


DAILY_BOARD_MIN = 5  # finished players needed before the live daily board shows any row


def score_entry_list(*, user, filters: dict | None = None) -> ScoreEntryQuerySet:
    """`filters["month"]` is a `(first, end)` date range: entries of revealed rounds dated in `[first, end)`."""
    filters = filters or {}
    qs = ScoreEntry.objects.visible_to(user)
    if challenge_id := filters.get("challenge_id"):
        qs = qs.filter(challenge_id=challenge_id)
    if user_id := filters.get("user_id"):
        qs = qs.filter(user_id=user_id)
    if month := filters.get("month"):
        qs = qs.filter(challenge__date__gte=month[0], challenge__date__lt=month[1], challenge__status="revealed")
    return qs


def score_month_get() -> dict:
    """The month the boards show: the current one (Europe/Zagreb) once it has a revealed round, else the previous one.

    `{first, end, key: "YYYY-MM", is_previous_month}`. When neither has a revealed round (a brand new game)
    it is the empty current month.
    """

    def has_rounds(first: date, end: date) -> bool:
        return challenge_list(user=None, filters={"status": "revealed"}).filter(date__gte=first, date__lt=end).exists()

    first = timezone.localdate().replace(day=1)
    end = (first + timedelta(days=32)).replace(day=1)
    previous = (first - timedelta(days=1)).replace(day=1)
    if not has_rounds(first, end) and has_rounds(previous, first):
        return {"first": previous, "end": first, "key": f"{previous:%Y-%m}", "is_previous_month": True}
    return {"first": first, "end": end, "key": f"{first:%Y-%m}", "is_previous_month": False}


def score_stats_list(*, user, month: dict | None = None) -> UserQuerySet:
    """Users annotated with `points`, `challenges_played`, `jury_accuracy` (0-1 or None), `fooled_count`.

    All-time, or limited to `month` (from `score_month_get`).
    """
    span = (month["first"], month["end"]) if month else None
    entries = score_entry_list(user=None, filters={"month": span}).filter(user=OuterRef("pk"))
    points = entries.order_by().values("user").annotate(total=Sum("points")).values("total")
    revealed = challenge_list(user=None, filters={"status": "revealed"})
    majority_votes = jury_majority_vote_list(user=None).filter(user=OuterRef("pk"))
    correct_votes = jury_correct_vote_list(user=None).filter(user=OuterRef("pk"))
    if span:
        revealed = revealed.filter(date__gte=span[0], date__lt=span[1])
        majority_votes = majority_votes.filter(item__challenge__date__gte=span[0], item__challenge__date__lt=span[1])
        correct_votes = correct_votes.filter(item__challenge__date__gte=span[0], item__challenge__date__lt=span[1])
    played = revealed.filter(
        Exists(submission_list(user=None).filter(challenge_id=OuterRef("pk"), user_id=OuterRef(OuterRef("pk"))))
        | Exists(vote_list(user=None).filter(item__challenge_id=OuterRef("pk"), user_id=OuterRef(OuterRef("pk"))))
    ).order_by()
    return (
        user_list(user=user)
        .annotate(
            points=Coalesce(Subquery(points), Value(0)),
            challenges_played=SubqueryCount(played),
            fooled_count=SubqueryCount(entries.filter(role=ScoreEntry.Role.PLAYER)),
            majority_votes=SubqueryCount(majority_votes),
            correct_votes=SubqueryCount(correct_votes),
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


def _population(*, user, month: dict | None = None) -> UserQuerySet:
    return (
        score_stats_list(user=user, month=month)
        .filter(is_active=True, is_staff=False)
        .filter(Q(challenges_played__gt=0) | ~Q(points=0))
    )


def score_leaderboard_list(*, month: dict):
    """Monthly leaderboard (nicknames and tallies only), so it uses the system scope on purpose.

    Ties share a rank (`Rank`: 1, 2, 2, 4), then nickname.
    """
    return (
        _population(user=None, month=month)
        .annotate(rank=Window(Rank(), order_by=F("points").desc()))
        .order_by("-points", "nickname")
    )


def score_daily_board_get(*, user_id: int | None = None) -> dict:
    """Live board of the open round: `{challenge_id, finished, required, rows}`, see PLAN section 11.

    Only players who judged everything and picked are counted. Points follow the final rules over the votes cast
    so far (nothing is in the ledger yet). `rows` is empty until `DAILY_BOARD_MIN` players have finished.
    """
    challenge = challenge_list(user=None, filters={"status": "open"}).first()
    if challenge is None:
        return {"challenge_id": None, "finished": 0, "required": DAILY_BOARD_MIN, "rows": []}
    players = jury_finished_user_list(user=None, challenge_id=challenge.id).filter(is_active=True, is_staff=False)
    finished = players.count()
    rows: list[dict] = []
    if finished >= DAILY_BOARD_MIN:
        good_votes = jury_live_correct_vote_list(user=None, challenge_id=challenge.id).filter(user=OuterRef("pk"))
        good_picks = submission_list(user=None, filters={"challenge_id": challenge.id}).filter(
            user_id=OuterRef("pk"), content_id__in=jury_live_accepted_content_list(user=None, challenge_id=challenge.id)
        )
        ranked = (
            players.annotate(points=SubqueryCount(good_votes) + SubqueryCount(good_picks))
            .annotate(rank=Window(Rank(), order_by=F("points").desc()))
            .order_by("-points", "nickname")
        )
        rows = [
            {"rank": row.rank, "nickname": row.nickname, "points": row.points, "is_me": row.pk == user_id}
            for row in ranked
        ]
    return {"challenge_id": challenge.id, "finished": finished, "required": DAILY_BOARD_MIN, "rows": rows}


def score_my_stats_get(*, user, month: dict) -> dict:
    """`total_points` and the other tallies are all-time; `rank` is in the monthly leaderboard of `month`."""
    me = score_stats_list(user=user).get(pk=user.pk)
    mine = score_stats_list(user=user, month=month).get(pk=user.pk)
    in_population = not me.is_staff and (mine.challenges_played > 0 or mine.points != 0)
    rank = (
        _population(user=None, month=month).filter(points__gt=mine.points).count() + 1 if in_population else None
    )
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
