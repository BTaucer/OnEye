from django.core.files.storage import default_storage
from django.db.models import BooleanField, Case, CharField, Count, ExpressionWrapper, F, FloatField, Q, Value, When
from django.db.models.functions import Cast, TruncDate

from apps.analytics.models import ActivityEvent, ActivityEventQuerySet
from apps.challenges.selectors import challenge_list, submission_list
from apps.juries.models import JuryItem
from apps.juries.selectors import vote_list
from apps.scores.selectors import score_entry_list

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
    return vote_list(user=user, filters=filters).filter(item__challenge__status="revealed").order_by()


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
