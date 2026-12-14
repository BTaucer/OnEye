from django.core.files.storage import default_storage
from django.db.models import (
    Avg,
    BooleanField,
    Case,
    CharField,
    Count,
    ExpressionWrapper,
    Exists,
    F,
    FloatField,
    Max,
    Min,
    OuterRef,
    Q,
    Subquery,
    Value,
    When,
)
from django.db.models.functions import Cast, TruncDate

from apps.analytics.models import ActivityEvent, ActivityEventQuerySet
from apps.challenges.db import SubqueryCount
from apps.challenges.selectors import challenge_list, submission_list
from apps.juries.models import JuryItem
from apps.juries.selectors import vote_list
from apps.scores.selectors import score_entry_list
from apps.users.selectors import user_list

TOP_FOOLING_LIMIT = 10
EXPORT_TABLES = ("votes", "submissions", "events", "scores")

# A vote is correct when it matches the truth: accept a real image, reject an AI image.
_CORRECT = (Q(decision="accept") & Q(item__content__origin="real")) | (
    Q(decision="reject") & Q(item__content__origin="ai")
)
_DECIDED = [JuryItem.Decision.ACCEPTED, JuryItem.Decision.REJECTED]
_AGREES = (Q(decision="accept") & Q(item__decision=JuryItem.Decision.ACCEPTED)) | (
    Q(decision="reject") & Q(item__decision=JuryItem.Decision.REJECTED)
)


def activity_event_list(*, user, filters: dict | None = None) -> ActivityEventQuerySet:
    qs = ActivityEvent.objects.visible_to(user)
    if challenge_id := (filters or {}).get("challenge_id"):
        qs = qs.filter(challenge_id=challenge_id)
    return qs


def _revealed_vote_list(*, user, filters: dict | None):
    """Votes on revealed rounds only: origin is never read from an unrevealed round."""
    return (
        vote_list(user=user, filters=filters)
        .filter(item__challenge__status="revealed", user__is_staff=False)
        .order_by()
    )


def _share(part: int, whole: int) -> float | None:
    return part / whole if whole else None


def _participation_by_day(*, user, filters: dict | None) -> list[dict]:
    filters = filters or {}
    events = (
        activity_event_list(user=user, filters=filters)
        .annotate(day=TruncDate("created_at"))
        .order_by()
        .values("day")
        .annotate(n=Count("user", distinct=True))
    )
    submissions = (
        submission_list(user=user, filters=filters)
        .annotate(day=TruncDate("created_at"))
        .order_by()
        .values("day")
        .annotate(n=Count("id"))
    )
    votes = (
        vote_list(user=user, filters=filters)
        .annotate(day=TruncDate("created_at"))
        .order_by()
        .values("day")
        .annotate(n=Count("id"))
    )
    days: dict = {}
    for key, rows in (("active_users", events), ("submissions", submissions), ("votes", votes)):
        for row in rows:
            days.setdefault(row["day"], {"active_users": 0, "submissions": 0, "votes": 0})[key] = row["n"]
    return [{"date": day.isoformat(), **counts} for day, counts in sorted(days.items())]


def _vote_totals(*, user, filters: dict | None) -> dict:
    return _revealed_vote_list(user=user, filters=filters).aggregate(
        total=Count("id"),
        correct=Count("id", filter=_CORRECT),
        ai_total=Count("id", filter=Q(item__content__origin="ai")),
        ai_correct=Count("id", filter=_CORRECT & Q(item__content__origin="ai")),
        real_total=Count("id", filter=Q(item__content__origin="real")),
        real_correct=Count("id", filter=_CORRECT & Q(item__content__origin="real")),
        decided=Count("id", filter=Q(item__decision__in=_DECIDED)),
        agreeing=Count("id", filter=_AGREES),
    )


def _item_totals(*, user, filters: dict | None) -> dict:
    challenges = challenge_list(user=user, filters={"status": "revealed"})
    if challenge_id := (filters or {}).get("challenge_id"):
        challenges = challenges.filter(pk=challenge_id)
    accepted_real = Q(jury_items__decision="accepted", jury_items__content__origin="real")
    rejected_ai = Q(jury_items__decision="rejected", jury_items__content__origin="ai")
    decided = Q(jury_items__decision__in=_DECIDED)
    return challenges.order_by().aggregate(
        correct=Count("jury_items", filter=accepted_real | rejected_ai),
        incorrect=Count("jury_items", filter=decided & ~(accepted_real | rejected_ai)),
        no_majority=Count("jury_items", filter=Q(jury_items__decision="no_majority")),
    )


def _user_accuracy(*, user, filters: dict | None) -> list[dict]:
    rows = (
        _revealed_vote_list(user=user, filters=filters)
        .values("user__pseudonym")
        .annotate(votes=Count("id"), correct=Count("id", filter=_CORRECT))
        .annotate(
            accuracy=ExpressionWrapper(
                Cast(F("correct"), FloatField()) / Cast(F("votes"), FloatField()), output_field=FloatField()
            )
        )
        .order_by("-votes", "user__pseudonym")
    )
    return [{"pseudonym": str(r["user__pseudonym"]), "votes": r["votes"], "accuracy": r["accuracy"]} for r in rows]


def _most_fooling(*, user, filters: dict | None) -> list[dict]:
    rows = (
        _revealed_vote_list(user=user, filters=filters)
        .values("item__content_id", "item__content__origin", "item__content__image")
        .annotate(votes=Count("id"), wrong=Count("id", filter=~_CORRECT))
        .annotate(
            fooled_share=ExpressionWrapper(
                Cast(F("wrong"), FloatField()) / Cast(F("votes"), FloatField()), output_field=FloatField()
            )
        )
        .order_by("-fooled_share", "-votes", "item__content_id")[:TOP_FOOLING_LIMIT]
    )
    return [
        {
            "content_id": r["item__content_id"],
            "image_url": default_storage.url(r["item__content__image"]),
            "origin": r["item__content__origin"],
            "fooled_share": r["fooled_share"],
            "votes": r["votes"],
        }
        for r in rows
    ]


def _ratio(part: str, whole: str) -> ExpressionWrapper:
    return ExpressionWrapper(Cast(F(part), FloatField()) / Cast(F(whole), FloatField()), output_field=FloatField())


def _accuracy_by_day(*, user, filters: dict | None) -> list[dict]:
    """Per challenge date (revealed rounds): jury accuracy and the share of player picks that fooled the jury."""
    votes = (
        _revealed_vote_list(user=user, filters=filters)
        .values("item__challenge__date")
        .annotate(votes=Count("id"), correct=Count("id", filter=_CORRECT))
    )
    accepted = JuryItem.objects.filter(
        challenge_id=OuterRef("challenge_id"), content_id=OuterRef("content_id"), decision=JuryItem.Decision.ACCEPTED
    )
    picks = (
        submission_list(user=user, filters=filters)
        .filter(challenge__status="revealed", user__is_staff=False)
        .order_by()
        .values("challenge__date")
        .annotate(picks=Count("id"), fooled=Count("id", filter=Exists(accepted)))
    )
    days: dict = {}
    for row in votes:
        days.setdefault(row["item__challenge__date"], {})["votes"] = (row["votes"], row["correct"])
    for row in picks:
        days.setdefault(row["challenge__date"], {})["picks"] = (row["picks"], row["fooled"])
    result = []
    for day, parts in sorted(days.items()):
        vote_count, correct = parts.get("votes", (0, 0))
        pick_count, fooled = parts.get("picks", (0, 0))
        result.append(
            {
                "date": day.isoformat(),
                "votes": vote_count,
                "jury_accuracy": _share(correct, vote_count),
                "picks": pick_count,
                "fooled_share": _share(fooled, pick_count),
            }
        )
    return result


def _learning(*, user, filters: dict | None) -> dict:
    """Compare each non-staff voter's accuracy on their first and last voting day (revealed rounds)."""
    votes = _revealed_vote_list(user=user, filters=filters)
    own = votes.filter(user=OuterRef("pk"))
    per_user = own.values("user")
    day = "item__challenge__date"

    def day_votes(day_ref: str):
        return own.filter(**{day: OuterRef(day_ref)})

    rows = (
        user_list(user=user)
        .filter(is_staff=False)
        .annotate(
            first_day=Subquery(per_user.annotate(d=Min(day)).values("d")[:1]),
            last_day=Subquery(per_user.annotate(d=Max(day)).values("d")[:1]),
        )
        .filter(first_day__lt=F("last_day"))
        .annotate(
            first_votes=SubqueryCount(day_votes("first_day")),
            first_correct=SubqueryCount(day_votes("first_day").filter(_CORRECT)),
            last_votes=SubqueryCount(day_votes("last_day")),
            last_correct=SubqueryCount(day_votes("last_day").filter(_CORRECT)),
        )
        .annotate(first_acc=_ratio("first_correct", "first_votes"), last_acc=_ratio("last_correct", "last_votes"))
    )
    totals = rows.aggregate(
        first=Avg("first_acc"),
        last=Avg("last_acc"),
        compared=Count("pk"),
        improved=Count("pk", filter=Q(last_acc__gt=F("first_acc"))),
    )
    return {
        "first_day_accuracy": totals["first"],
        "last_day_accuracy": totals["last"],
        "users_improved": totals["improved"],
        "users_compared": totals["compared"],
    }


def _content_accuracy(*, user, filters: dict | None) -> list[dict]:
    """Every content voted on in revealed rounds, hardest (lowest correct share) first."""
    correct_decision = (Q(item__decision="accepted") & Q(item__content__origin="real")) | (
        Q(item__decision="rejected") & Q(item__content__origin="ai")
    )
    rows = (
        _revealed_vote_list(user=user, filters=filters)
        .values("item__content_id", "item__content__origin", "item__content__image")
        .annotate(
            votes=Count("id"),
            correct=Count("id", filter=_CORRECT),
            decision_correct_count=Count("item", distinct=True, filter=correct_decision),
            rounds=Count("item__challenge", distinct=True),
        )
        .annotate(correct_share=_ratio("correct", "votes"))
        .order_by("correct_share", "-votes", "item__content_id")
    )
    return [
        {
            "content_id": r["item__content_id"],
            "image_url": default_storage.url(r["item__content__image"]),
            "origin": r["item__content__origin"],
            "votes": r["votes"],
            "correct_share": r["correct_share"],
            "decision_correct_count": r["decision_correct_count"],
            "rounds": r["rounds"],
        }
        for r in rows
    ]


def analytics_overview_get(*, user, filters: dict | None = None) -> dict:
    """Staff analytics over revealed rounds; a fixed number of queries whatever the row count."""
    votes = _vote_totals(user=user, filters=filters)
    return {
        "participation_by_day": _participation_by_day(user=user, filters=filters),
        "detection_accuracy": {
            "overall": _share(votes["correct"], votes["total"]),
            "ai": _share(votes["ai_correct"], votes["ai_total"]),
            "real": _share(votes["real_correct"], votes["real_total"]),
        },
        "juror_agreement": _share(votes["agreeing"], votes["decided"]),
        "items": _item_totals(user=user, filters=filters),
        "user_accuracy": _user_accuracy(user=user, filters=filters),
        "most_fooling": _most_fooling(user=user, filters=filters),
        "accuracy_by_day": _accuracy_by_day(user=user, filters=filters),
        "learning": _learning(user=user, filters=filters),
        "content_accuracy": _content_accuracy(user=user, filters=filters),
    }


def analytics_export_get(*, user, table: str, filters: dict | None = None) -> tuple[list[str], object]:
    """`(columns, rows)` for a CSV export; rows is a lazy iterator of tuples. Users appear as pseudonym only."""
    revealed = Q(item__challenge__status="revealed")
    if table == "votes":
        qs = vote_list(user=user, filters=filters).annotate(
            challenge_date=F("item__challenge__date"),
            content_id=F("item__content_id"),
            origin=Case(When(revealed, then=F("item__content__origin")), default=Value(""), output_field=CharField()),
            correct=Case(
                When(~revealed, then=Value(None)),
                When(_CORRECT, then=Value(True)),
                default=Value(False),
                output_field=BooleanField(null=True),
            ),
        )
        columns = ["pseudonym", "challenge_date", "item_id", "content_id", "origin", "decision", "confidence", "correct", "created_at"]
        fields = ["user__pseudonym", "challenge_date", "item_id", "content_id", "origin", "decision", "confidence", "correct", "created_at"]
    elif table == "submissions":
        qs = submission_list(user=user, filters=filters).annotate(challenge_date=F("challenge__date"))
        columns = ["pseudonym", "challenge_date", "content_id", "created_at"]
        fields = ["user__pseudonym", "challenge_date", "content_id", "created_at"]
    elif table == "events":
        qs = activity_event_list(user=user, filters=filters)
        columns = ["pseudonym", "event", "challenge_id", "created_at"]
        fields = ["user__pseudonym", "event", "challenge_id", "created_at"]
    elif table == "scores":
        qs = score_entry_list(user=user, filters=filters).annotate(challenge_date=F("challenge__date"))
        columns = ["pseudonym", "challenge_date", "role", "points", "reason", "created_at"]
        fields = ["user__pseudonym", "challenge_date", "role", "points", "reason", "created_at"]
    else:
        raise ValueError(table)
    return columns, qs.order_by("created_at", "id").values_list(*fields).iterator(chunk_size=2000)
