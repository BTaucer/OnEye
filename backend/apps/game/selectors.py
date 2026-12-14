from datetime import timedelta

from django.db.models import F
from django.utils import timezone

from apps.challenges.models import Challenge
from apps.challenges.selectors import (
    challenge_current_get,
    challenge_detail_get,
    challenge_get,
    challenge_last_revealed_get,
    submission_find,
)
from apps.juries.selectors import (
    challenge_stats_get,
    jury_item_list,
    jury_item_list_reveal,
    jury_member_exists,
    jury_member_list,
    jury_member_stats_list,
    jury_progress_get,
)
from apps.scores.selectors import score_leaderboard_list, score_my_stats_get, score_round_points_get
from apps.users.selectors import user_list

TOP_SIZE = 5
ACTIVE_DAYS = 7
LABEL_SELECT = "Odaberi sliku koja najvjerojatnije zavarava porotu"
LABEL_JURY = "Sudjeluj u poroti"


def today_get(*, user) -> dict:
    challenge = challenge_current_get(user=user)
    submission = None
    is_juror = False
    progress = None
    if challenge is not None:
        submission = submission_find(user=user, challenge_id=challenge.id, user_id=user.id)
        is_juror = jury_member_exists(user=user, challenge_id=challenge.id)
        if is_juror and challenge.status == Challenge.Status.VOTING:
            progress = jury_progress_get(user=user, challenge_id=challenge.id)

    tasks = []
    if challenge is not None and challenge.status in (Challenge.Status.SELECTION, Challenge.Status.VOTING):
        tasks.append({"key": "select", "label": LABEL_SELECT, "done": submission is not None})
        if progress is not None:
            tasks.append({"key": "jury", "label": LABEL_JURY, "done": progress["voted"] >= progress["total"]})

    stats = score_my_stats_get(user=user)
    last_revealed = challenge_last_revealed_get(user=user)
    return {
        "challenge": challenge,
        "my_submission": submission,
        "is_juror": is_juror,
        "jury_progress": progress,
        "tasks": tasks,
        "total_points": stats["total_points"],
        "rank": stats["rank"],
        "leaderboard_top": score_leaderboard_list()[:TOP_SIZE],
        "last_revealed_challenge_id": last_revealed.id if last_revealed else None,
    }


def reveal_get(*, user, challenge_id: int) -> dict:
    items = jury_item_list_reveal(user=user, challenge_id=challenge_id)  # raises unless revealed
    return {
        "challenge": challenge_get(user=user, challenge_id=challenge_id),
        "items": items,
        "my_points": score_round_points_get(user=user, challenge_id=challenge_id),
    }


def dashboard_get(*, user) -> dict:
    users = user_list(user=user)
    challenge = challenge_current_get(user=user)
    summary = None
    if challenge is not None:
        stats = challenge_stats_get(user=user, challenge_id=challenge.id)
        jurors = jury_member_list(user=user, challenge_id=challenge.id)
        summary = {
            "id": challenge.id,
            "title": challenge.title,
            "status": challenge.status,
            "submissions": stats.submissions_count,
            "votes": stats.votes_count,
            "jurors_done": jurors.filter(voted__gte=F("total")).count(),
            "jurors_total": stats.jurors_count,
        }
    return {
        "users_total": users.count(),
        "users_active_7d": users.filter(last_seen_at__gte=timezone.now() - timedelta(days=ACTIVE_DAYS)).count(),
        "challenge": summary,
    }


def challenge_backoffice_get(*, user, challenge_id: int) -> dict:
    """Full staff view of a challenge, origin included."""
    challenge = challenge_detail_get(user=user, challenge_id=challenge_id)
    return {
        "challenge": challenge,
        "ai_option_ids": [content.id for content in challenge.ai_options.all()],
        "real_content_ids": [content.id for content in challenge.real_contents.all()],
        "submissions": challenge_stats_get(user=user, challenge_id=challenge_id).submissions_count,
        "jurors": jury_member_stats_list(user=user, challenge_id=challenge_id),
        "items": jury_item_list(user=user, challenge_id=challenge_id),
    }
