from datetime import timedelta

from django.db.models import Exists, F, OuterRef
from django.utils import timezone

from apps.challenges.models import Challenge, ChallengeQuerySet
from apps.challenges.policies import player_check
from apps.challenges.selectors import (
    challenge_current_get,
    challenge_detail_get,
    challenge_get,
    challenge_last_revealed_get,
    challenge_list,
    challenge_next_scheduled_get,
    challenge_pick_option_list,
    challenge_upcoming_list,
    submission_find,
    submission_list,
)
from apps.contents.models import ContentQuerySet
from apps.contents.selectors import content_pool_stats
from apps.core.exceptions import ApplicationError
from apps.game.schedule import DAILY_AI, DAILY_REAL
from apps.juries.selectors import (
    challenge_stats_get,
    jury_item_list,
    jury_item_list_own_result,
    jury_item_list_reveal,
    jury_own_result_counts_get,
    jury_progress_get,
    jury_voter_list,
    vote_list,
)
from apps.scores.selectors import (
    score_entry_list,
    score_leaderboard_list,
    score_month_get,
    score_my_stats_get,
    score_round_points_get,
)
from apps.users.selectors import user_list

TOP_SIZE = 5
ACTIVE_DAYS = 7
UPCOMING_DAYS = 7


def _step_get(*, user, challenge: Challenge | None, next_challenge: Challenge | None, submission, progress):
    """What the player should do now: `{key, deadline}`; see PLAN section 10."""
    if user.is_staff:
        return {"key": "admin", "deadline": None}
    if challenge is None or challenge.status == Challenge.Status.REVEALED:
        past_round = challenge is not None and challenge.date >= timezone.localdate()
        if next_challenge is not None and not past_round:
            return {"key": "upcoming", "deadline": next_challenge.opens_at}
        if challenge is None:
            return {"key": "no_challenge", "deadline": None}
        return {"key": "results", "deadline": None}
    if not progress["done"]:
        return {"key": "vote", "deadline": challenge.closes_at}
    if submission is None:
        return {"key": "pick", "deadline": challenge.closes_at}
    return {"key": "done", "deadline": challenge.closes_at}


def today_get(*, user) -> dict:
    challenge = challenge_current_get(user=user)
    submission = None
    progress = None
    if challenge is not None:
        submission = submission_find(user=user, challenge_id=challenge.id, user_id=user.id)
        if challenge.status == Challenge.Status.OPEN and not user.is_staff:
            progress = jury_progress_get(user=user, challenge_id=challenge.id)

    # Drafts are invisible to players, so the schedule teaser is read with the system scope (no image data).
    next_challenge = challenge_next_scheduled_get(user=None, now=timezone.now())
    month = score_month_get()
    stats = score_my_stats_get(user=user, month=month)
    last_revealed = challenge_last_revealed_get(user=user)
    return {
        "challenge": challenge,
        "my_submission": submission,
        "progress": None if progress is None else {"voted": progress["voted"], "total": progress["total"]},
        "step": _step_get(
            user=user, challenge=challenge, next_challenge=next_challenge, submission=submission, progress=progress
        ),
        "next_challenge": next_challenge,
        "total_points": stats["total_points"],
        "rank": stats["rank"],
        "leaderboard_top": score_leaderboard_list(month=month)[:TOP_SIZE],
        "last_revealed_challenge_id": last_revealed.id if last_revealed else None,
    }


def option_list_get(*, user, challenge_id: int) -> ContentQuerySet:
    """The AI images to pick from, labelled for the player; only once they judged every image."""
    player_check(user=user)
    challenge = challenge_get(user=user, challenge_id=challenge_id)
    if challenge.status != Challenge.Status.OPEN:
        raise ApplicationError("Odabir slike trenutno nije otvoren.")
    if not jury_progress_get(user=user, challenge_id=challenge.id)["done"]:
        raise ApplicationError("Najprije ocijeni sve slike.")
    return challenge_pick_option_list(user=user, challenge_id=challenge.id)


def my_result_get(*, user, challenge_id: int) -> dict:
    """The player's own result: origin, own vote and whether it was right. Only after judging and picking."""
    player_check(user=user)
    challenge = challenge_get(user=user, challenge_id=challenge_id)
    if challenge.status == Challenge.Status.DRAFT:
        raise ApplicationError("Izazov još nije otvoren.")
    if not jury_progress_get(user=user, challenge_id=challenge.id)["done"]:
        raise ApplicationError("Najprije ocijeni sve slike.")
    if submission_find(user=user, challenge_id=challenge.id, user_id=user.id) is None:
        raise ApplicationError("Najprije odaberi sliku.")
    return {
        "items": jury_item_list_own_result(user=user, challenge_id=challenge.id),
        **jury_own_result_counts_get(user=user, challenge_id=challenge.id),
    }


def reveal_get(*, user, challenge_id: int) -> dict:
    items = jury_item_list_reveal(user=user, challenge_id=challenge_id)  # raises unless revealed
    return {
        "challenge": challenge_get(user=user, challenge_id=challenge_id),
        "items": items,
        "my_points": score_round_points_get(user=user, challenge_id=challenge_id),
    }


def _pool_get(*, user) -> dict:
    """Images left in this cycle, all images, and how many full days the cycle still covers."""
    stats = content_pool_stats(user=user)
    return {**stats, "days": min(stats["ai"] // DAILY_AI, stats["real"] // DAILY_REAL)}


def _upcoming_get(*, user, pool: dict) -> list[dict]:
    """Today plus the next 6 days (Europe/Zagreb dates) with the challenge prepared for each, if any.

    `auto` marks a day without a challenge that the scheduler will fill from the images.
    """
    today = timezone.localdate()
    days = [today + timedelta(days=n) for n in range(UPCOMING_DAYS)]
    by_date = {c.date: c for c in challenge_upcoming_list(user=user, first=days[0], last=days[-1])}
    enough = pool["ai_total"] >= DAILY_AI and pool["real_total"] >= DAILY_REAL
    return [
        {
            "date": day,
            "challenge_id": by_date[day].id if day in by_date else None,
            "title": by_date[day].title if day in by_date else None,
            "status": by_date[day].status if day in by_date else None,
            "auto": day not in by_date and enough,
        }
        for day in days
    ]


def dashboard_get(*, user) -> dict:
    users = user_list(user=user)
    challenge = challenge_current_get(user=user)
    summary = None
    if challenge is not None:
        stats = challenge_stats_get(user=user, challenge_id=challenge.id)
        voters = jury_voter_list(user=user, challenge_id=challenge.id)
        summary = {
            "id": challenge.id,
            "title": challenge.title,
            "status": challenge.status,
            "submissions": stats.submissions_count,
            "votes": stats.votes_count,
            "jurors_done": voters.filter(voted__gte=F("total")).count(),
            "jurors_total": voters.count(),
        }
    pool = _pool_get(user=user)
    return {
        "users_total": users.count(),
        "users_active_7d": users.filter(last_seen_at__gte=timezone.now() - timedelta(days=ACTIVE_DAYS)).count(),
        "challenge": summary,
        "pool": pool,
        "upcoming": _upcoming_get(user=user, pool=pool),
    }


def challenge_backoffice_get(*, user, challenge_id: int) -> dict:
    """Full staff view of a challenge, origin included."""
    challenge = challenge_detail_get(user=user, challenge_id=challenge_id)
    return {
        "challenge": challenge,
        "ai_option_ids": [content.id for content in challenge.ai_options.all()],
        "real_content_ids": [content.id for content in challenge.real_contents.all()],
        "submissions": challenge_stats_get(user=user, challenge_id=challenge_id).submissions_count,
        "jurors": jury_voter_list(user=user, challenge_id=challenge_id),
        "items": jury_item_list(user=user, challenge_id=challenge_id),
    }


def challenge_draft_unplayed_list(*, user) -> ChallengeQuerySet:
    """Drafts nobody has touched: no votes, submissions or ledger rows.

    A draft that was re-opened after a migration can hold them; such a draft must never be deleted.
    """
    votes = vote_list(user=user).filter(item__challenge_id=OuterRef("pk"))
    picks = submission_list(user=user).filter(challenge_id=OuterRef("pk"))
    ledger = score_entry_list(user=user).filter(challenge_id=OuterRef("pk"))
    return challenge_list(user=user, filters={"status": Challenge.Status.DRAFT}).filter(
        ~Exists(votes), ~Exists(picks), ~Exists(ledger)
    )
