from datetime import date, datetime, timedelta, timezone as dt_timezone

import pytest
from django.core.exceptions import PermissionDenied
from django.core.management import call_command
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from apps.challenges.models import Challenge
from apps.challenges.services import challenge_create, submission_create
from apps.contents.services import content_create
from apps.contents.tests.helpers import image_upload
from apps.core.exceptions import ApplicationError
from apps.game.services import round_advance_due, round_close, round_start_voting
from apps.game.tests.helpers import (
    challenge_make,
    contents_make,
    round_to_selection,
    round_to_voting,
    votes_cast,
)
from apps.juries.models import JuryMember, Vote
from apps.juries.selectors import jury_item_list, jury_item_list_for_juror
from apps.juries.services import jury_item_report, vote_create

pytestmark = pytest.mark.django_db

ADMIN_MESSAGE = "Administratori ne sudjeluju u igri."


def _users(make_user, n: int, prefix: str = "u"):
    users = [make_user(f"{prefix}{i}@example.com") for i in range(n)]
    return users


def _jurors(challenge) -> set[int]:
    return set(JuryMember.objects.filter(challenge=challenge).values_list("user_id", flat=True))  # layers: allow test


def _draft(staff, ai, real, *, day: date, starts_in: timedelta, **extra) -> Challenge:
    now = timezone.now()
    return challenge_create(
        user=staff,
        data={
            "date": day,
            "title": f"Dan {day}",
            "ai_option_ids": [c.id for c in ai],
            "real_content_ids": [c.id for c in real],
            "selection_starts_at": now + starts_in,
            "selection_ends_at": now + starts_in + timedelta(hours=8),
            "voting_ends_at": now + starts_in + timedelta(hours=13),
            **extra,
        },
    )


# --- time zone ---------------------------------------------------------------------------------------------------


def test_naive_admin_datetime_is_zagreb(client, staff):
    ai, real = contents_make(staff)
    client.force_login(staff)
    body = {
        "date": "2026-12-15",
        "title": "Dan",
        "ai_option_ids": [c.id for c in ai],
        "real_content_ids": [c.id for c in real],
        "selection_starts_at": "2026-12-15T08:00",
        "selection_ends_at": "2026-12-15T16:00",
        "voting_ends_at": "2026-12-15T21:00",
    }
    response = client.post("/api/backoffice/challenges/create/", body, format="json")
    assert response.status_code == 201, response.content
    challenge = Challenge.objects.get(pk=response.json()["id"])  # layers: allow test
    assert challenge.selection_starts_at == datetime(2026, 12, 15, 7, 0, tzinfo=dt_timezone.utc)
    assert challenge.jury_size is None
    assert response.json()["selection_starts_at"] == "2026-12-15T08:00:00+01:00"
    assert response.json()["jury_size"] is None


def test_selection_times_must_be_ordered(client, staff):
    ai, real = contents_make(staff)
    client.force_login(staff)
    base = {
        "date": "2026-12-15",
        "title": "Dan",
        "ai_option_ids": [c.id for c in ai],
        "real_content_ids": [c.id for c in real],
        "selection_ends_at": "2026-12-15T16:00",
        "voting_ends_at": "2026-12-15T21:00",
    }
    assert client.post("/api/backoffice/challenges/create/", base, format="json").status_code == 400  # start missing
    late = {**base, "selection_starts_at": "2026-12-15T16:00"}
    assert client.post("/api/backoffice/challenges/create/", late, format="json").status_code == 400
    ok = {**base, "selection_starts_at": "2026-12-15T08:00", "jury_size": None}
    assert client.post("/api/backoffice/challenges/create/", ok, format="json").status_code == 201


# --- game_advance opens drafts -----------------------------------------------------------------------------------


def test_advance_opens_due_drafts_and_skips_invalid(staff, capsys):
    ai, real = contents_make(staff)
    due = _draft(staff, ai, real, day=date(2026, 12, 20), starts_in=timedelta(minutes=-5))
    future = _draft(staff, ai, real, day=date(2026, 12, 21), starts_in=timedelta(hours=5))
    invalid = challenge_make(staff, ai[:1], real, day=date(2026, 12, 19))  # one AI image only
    Challenge.objects.filter(pk=invalid.pk).update(status="draft")  # layers: allow test
    call_command("game_advance")
    out = capsys.readouterr().out
    for challenge in (due, future, invalid):
        challenge.refresh_from_db()
    assert due.status == "selection"
    assert future.status == "draft"
    assert invalid.status == "draft"
    assert "preskočeno" in out and f"Izazov {invalid.id}" in out
    assert out.count(f"Izazov {invalid.id}") == 1
    assert round_advance_due(user=None) == [
        f"Izazov {invalid.id} ({invalid.date}): preskočeno, nije moguće otvoriti (Izazov treba barem 2 AI slike.)"
    ]


# --- jury selection ----------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("candidates", "jury_size", "expected"),
    [(10, None, 5), (7, None, 4), (4, None, 3), (2, None, 2), (10, 4, 4), (3, 8, 3)],
)
def test_jury_size_rule(staff, make_user, candidates, jury_size, expected):
    ai, real = contents_make(staff)
    users = _users(make_user, candidates)
    challenge = round_to_voting(
        staff, {u: ai[i % 3] for i, u in enumerate(users)}, ai, real, jury_size=jury_size
    )
    assert len(_jurors(challenge)) == expected


def test_staff_is_never_a_juror(staff, make_user):
    ai, real = contents_make(staff)
    users = _users(make_user, 4)
    other_staff = make_user("admin2@example.com", staff=True)
    other_staff.last_seen_at = timezone.now()
    other_staff.save(update_fields=["last_seen_at"])
    challenge = round_to_voting(staff, {u: ai[0] for u in users}, ai, real, jury_size=10)
    assert _jurors(challenge) == {u.id for u in users}


def test_jury_rotation_prefers_fewest_turns(staff, make_user):
    ai, real = contents_make(staff)
    users = _users(make_user, 6)
    picks = {u: ai[0] for u in users}
    turns = {u.id: 0 for u in users}
    for day in range(4):  # 4 rounds x 3 jurors out of 6 -> everybody exactly twice
        challenge = round_to_voting(staff, picks, ai, real, jury_size=3, day=date(2026, 12, 14) + timedelta(days=day))
        jurors = _jurors(challenge)
        assert len(jurors) == 3
        for juror_id in jurors:
            turns[juror_id] += 1
        # nobody serves a 2nd time while somebody has not served yet
        assert max(turns.values()) - min(turns.values()) <= 1
    assert set(turns.values()) == {2}


# --- admins do not play ------------------------------------------------------------------------------------------


def test_staff_cannot_submit_or_vote_or_report(client, staff, make_user):
    ai, real = contents_make(staff)
    challenge = round_to_selection(staff, ai, real)
    with pytest.raises(PermissionDenied, match=ADMIN_MESSAGE):
        submission_create(user=staff, challenge_id=challenge.id, content_id=ai[0].id)
    client.force_login(staff)
    response = client.post(f"/api/challenges/{challenge.id}/submit/", {"content_id": ai[0].id}, format="json")
    assert response.status_code == 403
    assert response.json()["message"] == ADMIN_MESSAGE

    users = _users(make_user, 3)
    voting = round_to_voting(staff, {u: ai[0] for u in users}, ai, real, day=date(2026, 12, 15), jury_size=3)
    item = jury_item_list(user=None, challenge_id=voting.id).first()
    with pytest.raises(PermissionDenied, match=ADMIN_MESSAGE):
        vote_create(user=staff, challenge_id=voting.id, item_id=item.id, decision="accept")
    with pytest.raises(PermissionDenied, match=ADMIN_MESSAGE):
        jury_item_list_for_juror(user=staff, challenge_id=voting.id)
    with pytest.raises(PermissionDenied, match=ADMIN_MESSAGE):
        jury_item_report(user=staff, challenge_id=voting.id, item_id=item.id, reason="x")
    assert client.get(f"/api/challenges/{voting.id}/jury/").json()["message"] == ADMIN_MESSAGE
    assert (
        client.post(
            f"/api/challenges/{voting.id}/jury/vote/", {"item_id": item.id, "decision": "accept"}, format="json"
        ).status_code
        == 403
    )


def test_staff_excluded_from_leaderboard_and_rank(client, staff, make_user):
    ai, real = contents_make(staff)
    users = _users(make_user, 3)
    challenge = round_to_voting(staff, {u: ai[0] for u in users}, ai, real, jury_size=3)
    decisions = {c.id: "accept" for c in ai + real}
    for user in users:
        votes_cast(user, challenge, decisions)
    round_close(user=staff, challenge_id=challenge.id)
    from apps.scores.models import ScoreEntry

    ScoreEntry.objects.create(user=staff, challenge=challenge, role="adjustment", points=50, reason="x")  # layers: allow test
    client.force_login(users[0])
    board = client.get("/api/scores/leaderboard/").json()
    assert len(board) == 3 and all(row["nickname"] != staff.nickname for row in board)
    client.force_login(staff)
    assert client.get("/api/scores/me/").json()["rank"] is None
    assert client.get("/api/game/today/").json()["rank"] is None
    client.force_login(users[0])
    assert client.get("/api/scores/me/").json()["rank"] == 1  # staff's 50 points do not outrank anyone


# --- today.step ----------------------------------------------------------------------------------------------------


def _today(client, user) -> dict:
    client.force_login(user)
    response = client.get("/api/game/today/")
    assert response.status_code == 200, response.content
    return response.json()


def test_step_no_challenge_and_upcoming(client, staff, player):
    assert _today(client, player)["step"] == {"key": "no_challenge", "deadline": None}
    assert _today(client, player)["next_challenge"] is None
    ai, real = contents_make(staff)
    draft = _draft(staff, ai, real, day=date(2026, 12, 30), starts_in=timedelta(hours=3))
    body = _today(client, player)
    assert body["step"]["key"] == "upcoming"
    assert body["step"]["deadline"] == body["next_challenge"]["selection_starts_at"]
    assert body["next_challenge"] == {
        "date": "2026-12-30",
        "title": "Dan 2026-12-30",
        "selection_starts_at": body["step"]["deadline"],
    }
    assert body["challenge"] is None
    assert "image" not in str(body) and str(ai[0].image.name) not in str(body)
    assert draft.id not in [body["challenge"] and body["challenge"]["id"]]
    # the nearest scheduled draft wins
    _draft(staff, ai, real, day=date(2026, 12, 29), starts_in=timedelta(hours=1))
    assert _today(client, player)["next_challenge"]["date"] == "2026-12-29"


def test_step_selection_and_wait_voting(client, staff, player):
    ai, real = contents_make(staff)
    challenge = round_to_selection(staff, ai, real)
    body = _today(client, player)
    assert body["step"]["key"] == "select"
    assert body["step"]["deadline"] == body["challenge"]["selection_ends_at"]
    assert body["challenge"]["selection_starts_at"]
    submission_create(user=player, challenge_id=challenge.id, content_id=ai[0].id)
    body = _today(client, player)
    assert body["step"] == {"key": "wait_voting", "deadline": body["challenge"]["selection_ends_at"]}


def test_step_voting_jury_and_wait_results(client, staff, make_user):
    ai, real = contents_make(staff)
    users = _users(make_user, 4)
    missed = make_user("missed@example.com")
    challenge = round_to_voting(staff, {u: ai[0] for u in users}, ai, real, jury_size=2)
    jurors = [u for u in users if u.id in _jurors(challenge)]
    non_jurors = [u for u in users if u.id not in _jurors(challenge)]
    assert len(jurors) == 2 and len(non_jurors) == 2

    body = _today(client, jurors[0])
    assert body["step"] == {"key": "jury", "deadline": body["challenge"]["voting_ends_at"]}
    assert _today(client, non_jurors[0])["step"]["key"] == "wait_results"
    assert _today(client, missed)["step"]["key"] == "wait_results"  # missed the selection

    votes_cast(jurors[0], challenge, {c.id: "accept" for c in ai + real})
    body = _today(client, jurors[0])
    assert body["jury_progress"]["voted"] == body["jury_progress"]["total"]
    assert body["step"] == {"key": "wait_results", "deadline": body["challenge"]["voting_ends_at"]}
    assert _today(client, jurors[1])["step"]["key"] == "jury"


def test_step_results_and_admin(client, staff, make_user):
    ai, real = contents_make(staff)
    users = _users(make_user, 3)
    challenge = round_to_voting(staff, {u: ai[0] for u in users}, ai, real, day=timezone.localdate(), jury_size=3)
    round_close(user=staff, challenge_id=challenge.id)
    assert _today(client, users[0])["step"] == {"key": "results", "deadline": None}
    assert _today(client, staff)["step"] == {"key": "admin", "deadline": None}
    # a revealed round of an earlier day does not hide the next scheduled one
    Challenge.objects.filter(pk=challenge.pk).update(date=timezone.localdate() - timedelta(days=1))  # layers: allow test
    assert _today(client, users[0])["step"]["key"] == "results"
    _draft(staff, ai, real, day=timezone.localdate() + timedelta(days=1), starts_in=timedelta(hours=2))
    body = _today(client, users[0])
    assert body["step"]["key"] == "upcoming" and body["next_challenge"] is not None


def test_today_query_count_is_constant(client, staff, make_user):
    ai, real = contents_make(staff, ai=6, real=6)
    users = _users(make_user, 3)
    challenge = round_to_voting(staff, {u: ai[0] for u in users}, ai, real, jury_size=3)
    client.force_login(users[0])

    def count() -> int:
        with CaptureQueriesContext(connection) as ctx:
            assert client.get("/api/game/today/").status_code == 200
        return len(ctx)

    small = count()
    more = _users(make_user, 8, prefix="more")
    for user in more:
        Vote.objects.create(user=user, item=jury_item_list(user=None, challenge_id=challenge.id).first(), decision="accept")
    _draft(staff, ai, real, day=date(2026, 12, 29), starts_in=timedelta(hours=1))
    assert count() == small


# --- backoffice ---------------------------------------------------------------------------------------------------


def test_dashboard_upcoming(client, staff):
    ai, real = contents_make(staff)
    today = timezone.localdate()
    tomorrow = _draft(staff, ai, real, day=today + timedelta(days=1), starts_in=timedelta(hours=1))
    far = _draft(staff, ai, real, day=today + timedelta(days=7), starts_in=timedelta(hours=2))  # outside the window
    client.force_login(staff)
    upcoming = client.get("/api/backoffice/dashboard/").json()["upcoming"]
    assert [row["date"] for row in upcoming] == [(today + timedelta(days=n)).isoformat() for n in range(7)]
    assert upcoming[1] == {
        "date": (today + timedelta(days=1)).isoformat(),
        "challenge_id": tomorrow.id,
        "title": tomorrow.title,
        "status": "draft",
    }
    assert upcoming[0] == {"date": today.isoformat(), "challenge_id": None, "title": None, "status": None}
    assert far.id not in [row["challenge_id"] for row in upcoming]


def test_dashboard_query_count_does_not_grow(client, staff):
    ai, real = contents_make(staff)
    client.force_login(staff)

    def count() -> int:
        with CaptureQueriesContext(connection) as ctx:
            assert client.get("/api/backoffice/dashboard/").status_code == 200
        return len(ctx)

    small = count()
    today = timezone.localdate()
    for n in range(6):
        _draft(staff, ai, real, day=today + timedelta(days=n), starts_in=timedelta(hours=n + 1))
    assert count() == small


def test_contents_unused_filter(client, staff):
    ai, real = contents_make(staff)
    spare = content_create(user=staff, image=image_upload(), origin="ai")
    _draft(staff, ai, real, day=date(2026, 12, 30), starts_in=timedelta(hours=3))
    client.force_login(staff)
    ids = [c["id"] for c in client.get("/api/backoffice/contents/", {"unused": "true"}).json()]
    assert ids == [spare.id]
    assert len(client.get("/api/backoffice/contents/").json()) == 6

    def count(params: dict) -> int:
        with CaptureQueriesContext(connection) as ctx:
            assert client.get("/api/backoffice/contents/", params).status_code == 200
        return len(ctx)

    small = count({"unused": "true"})
    for _ in range(5):
        content_create(user=staff, image=image_upload(), origin="real")
    assert count({"unused": "true"}) == small
