from datetime import date, datetime, timedelta, timezone as dt_timezone

import pytest
from django.core.exceptions import PermissionDenied
from django.core.management import call_command
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from apps.challenges.models import Challenge
from apps.challenges.services import challenge_create
from apps.contents.services import content_create
from apps.contents.tests.helpers import image_upload
from apps.game.services import pick_submit, round_advance_due, round_close
from apps.game.tests.helpers import (
    challenge_make,
    contents_make,
    round_played,
    round_to_open,
)
from apps.juries.models import Vote
from apps.juries.selectors import jury_item_list, jury_item_list_for_player
from apps.juries.services import jury_item_report, vote_create

pytestmark = pytest.mark.django_db

ADMIN_MESSAGE = "Administratori ne sudjeluju u igri."


def _users(make_user, n: int, prefix: str = "u"):
    return [make_user(f"{prefix}{i}@example.com") for i in range(n)]


def _draft(staff, ai, real, *, day: date, starts_in: timedelta, **extra) -> Challenge:
    now = timezone.now()
    return challenge_create(
        user=staff,
        data={
            "date": day,
            "title": f"Dan {day}",
            "ai_option_ids": [c.id for c in ai],
            "real_content_ids": [c.id for c in real],
            "opens_at": now + starts_in,
            "closes_at": now + starts_in + timedelta(hours=13),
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
        "opens_at": "2026-12-15T08:00",
        "closes_at": "2026-12-15T16:00",
    }
    response = client.post("/api/backoffice/challenges/create/", body, format="json")
    assert response.status_code == 201, response.content
    challenge = Challenge.objects.get(pk=response.json()["id"])  # layers: allow test
    assert challenge.opens_at == datetime(2026, 12, 15, 7, 0, tzinfo=dt_timezone.utc)
    assert response.json()["opens_at"] == "2026-12-15T08:00:00+01:00"
    assert "jury_size" not in response.json() and "selection_starts_at" not in response.json()


def test_times_default_to_the_whole_day_and_must_be_ordered(client, staff):
    ai, real = contents_make(staff)
    client.force_login(staff)
    base = {
        "date": "2026-12-15",
        "title": "Dan",
        "ai_option_ids": [c.id for c in ai],
        "real_content_ids": [c.id for c in real],
    }
    inverted = {**base, "opens_at": "2026-12-15T16:00", "closes_at": "2026-12-15T08:00"}
    assert client.post("/api/backoffice/challenges/create/", inverted, format="json").status_code == 400
    ok = client.post("/api/backoffice/challenges/create/", base, format="json")
    assert ok.status_code == 201
    assert ok.json()["opens_at"] == "2026-12-15T00:00:00+01:00"
    assert ok.json()["closes_at"] == "2026-12-16T00:00:00+01:00"
    # moving the date moves the whole-day default with it
    moved = client.post(f"/api/backoffice/challenges/{ok.json()['id']}/update/", {"date": "2026-12-20"}, format="json")
    assert moved.json()["opens_at"] == "2026-12-20T00:00:00+01:00"
    assert moved.json()["closes_at"] == "2026-12-21T00:00:00+01:00"
    assert client.post(f"/api/backoffice/challenges/{ok.json()['id']}/start-voting/").status_code == 404


# --- game_advance opens drafts -----------------------------------------------------------------------------------


def test_advance_opens_due_drafts_and_skips_invalid(staff, capsys):
    ai, real = contents_make(staff)
    due = _draft(staff, ai, real, day=date(2026, 12, 20), starts_in=timedelta(minutes=-5))
    future = _draft(staff, ai, real, day=date(2026, 12, 21), starts_in=timedelta(hours=5))
    invalid = challenge_make(staff, ai[:1], real, day=date(2026, 12, 19))  # one AI image only
    call_command("game_advance")
    out = capsys.readouterr().out
    for challenge in (due, future, invalid):
        challenge.refresh_from_db()
    assert due.status == "open"
    assert future.status == "draft"
    assert invalid.status == "draft"
    assert "preskočeno" in out and f"Izazov {invalid.id}" in out
    assert out.count(f"Izazov {invalid.id}") == 1
    assert round_advance_due(user=None) == [
        f"Izazov {invalid.id} ({invalid.date}): preskočeno, nije moguće otvoriti (Izazov treba barem 2 AI slike.)"
    ]


# --- admins do not play ------------------------------------------------------------------------------------------


def test_staff_cannot_submit_or_vote_or_report(client, staff, make_user):
    ai, real = contents_make(staff)
    challenge = round_to_open(staff, ai, real)
    item = jury_item_list(user=None, challenge_id=challenge.id).first()
    with pytest.raises(PermissionDenied, match=ADMIN_MESSAGE):
        pick_submit(user=staff, challenge_id=challenge.id, content_id=ai[0].id)
    client.force_login(staff)
    response = client.post(f"/api/challenges/{challenge.id}/submit/", {"content_id": ai[0].id}, format="json")
    assert response.status_code == 403
    assert response.json()["message"] == ADMIN_MESSAGE

    with pytest.raises(PermissionDenied, match=ADMIN_MESSAGE):
        vote_create(user=staff, challenge_id=challenge.id, item_id=item.id, decision="accept")
    with pytest.raises(PermissionDenied, match=ADMIN_MESSAGE):
        jury_item_list_for_player(user=staff, challenge_id=challenge.id)
    with pytest.raises(PermissionDenied, match=ADMIN_MESSAGE):
        jury_item_report(user=staff, challenge_id=challenge.id, item_id=item.id, reason="x")
    assert client.get(f"/api/challenges/{challenge.id}/jury/").json()["message"] == ADMIN_MESSAGE
    assert client.get(f"/api/challenges/{challenge.id}/my-result/").status_code == 403
    assert (
        client.post(
            f"/api/challenges/{challenge.id}/jury/vote/", {"item_id": item.id, "decision": "accept"}, format="json"
        ).status_code
        == 403
    )


def test_staff_excluded_from_leaderboard_and_rank(client, staff, make_user):
    ai, real = contents_make(staff)
    users = _users(make_user, 3)
    challenge = round_played(staff, {u: ai[0] for u in users}, ai, real, accept={*ai, *real})
    round_close(user=staff, challenge_id=challenge.id)
    from apps.scores.models import ScoreEntry

    ScoreEntry.objects.create(user=staff, challenge=challenge, role="adjustment", points=50, reason="x")  # layers: allow test
    client.force_login(users[0])
    board = client.get("/api/scores/leaderboard/").json()["rows"]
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
    assert body["step"]["deadline"] == body["next_challenge"]["opens_at"]
    assert body["next_challenge"] == {"date": "2026-12-30", "title": "Dan 2026-12-30", "opens_at": body["step"]["deadline"]}
    assert body["challenge"] is None
    assert "image" not in str(body) and str(ai[0].image.name) not in str(body)
    assert draft.id not in [body["challenge"] and body["challenge"]["id"]]
    # the nearest scheduled draft wins
    _draft(staff, ai, real, day=date(2026, 12, 29), starts_in=timedelta(hours=1))
    assert _today(client, player)["next_challenge"]["date"] == "2026-12-29"


def test_step_vote_pick_done(client, staff, player):
    ai, real = contents_make(staff)
    challenge = round_to_open(staff, ai, real)
    closes_at = _today(client, player)["challenge"]["closes_at"]

    body = _today(client, player)
    assert body["step"] == {"key": "vote", "deadline": closes_at}
    assert body["progress"] == {"voted": 0, "total": 5}

    items = list(jury_item_list(user=None, challenge_id=challenge.id))
    for item in items[:-1]:
        vote_create(user=player, challenge_id=challenge.id, item_id=item.id, decision="accept")
    body = _today(client, player)
    assert body["step"]["key"] == "vote" and body["progress"] == {"voted": 4, "total": 5}

    vote_create(user=player, challenge_id=challenge.id, item_id=items[-1].id, decision="reject")
    body = _today(client, player)
    assert body["step"] == {"key": "pick", "deadline": closes_at}
    assert body["progress"] == {"voted": 5, "total": 5}

    pick_submit(user=player, challenge_id=challenge.id, content_id=ai[0].id)
    body = _today(client, player)
    assert body["step"] == {"key": "done", "deadline": closes_at}
    assert body["my_submission"]["content_id"] == ai[0].id


def test_step_results_and_admin(client, staff, make_user):
    ai, real = contents_make(staff)
    users = _users(make_user, 3)
    challenge = round_played(staff, {u: ai[0] for u in users}, ai, real, day=timezone.localdate())
    round_close(user=staff, challenge_id=challenge.id)
    assert _today(client, users[0])["step"] == {"key": "results", "deadline": None}
    assert _today(client, staff)["step"] == {"key": "admin", "deadline": None}
    assert _today(client, staff)["progress"] is None
    # a revealed round of an earlier day does not hide the next scheduled one
    Challenge.objects.filter(pk=challenge.pk).update(date=timezone.localdate() - timedelta(days=1))  # layers: allow test
    assert _today(client, users[0])["step"]["key"] == "results"
    _draft(staff, ai, real, day=timezone.localdate() + timedelta(days=1), starts_in=timedelta(hours=2))
    body = _today(client, users[0])
    assert body["step"]["key"] == "upcoming" and body["next_challenge"] is not None


def test_open_round_is_current_otherwise_newest_revealed(client, staff, player):
    ai, real = contents_make(staff)
    older = round_to_open(staff, ai, real, day=date(2026, 12, 13))
    round_close(user=staff, challenge_id=older.id)
    ai2, real2 = contents_make(staff)
    newer = round_to_open(staff, ai2, real2, day=date(2026, 12, 14))
    assert _today(client, player)["challenge"]["id"] == newer.id
    round_close(user=staff, challenge_id=newer.id)
    assert _today(client, player)["challenge"]["id"] == newer.id  # newest revealed
    ai3, real3 = contents_make(staff)
    current = round_to_open(staff, ai3, real3, day=date(2026, 12, 12))  # an older date, but open
    assert _today(client, player)["challenge"]["id"] == current.id


def test_today_query_count_is_constant(client, staff, make_user):
    ai, real = contents_make(staff, ai=6, real=6)
    users = _users(make_user, 3)
    challenge = round_played(staff, {u: ai[0] for u in users}, ai, real)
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
        "auto": False,
    }
    assert upcoming[0] == {"date": today.isoformat(), "challenge_id": None, "title": None, "status": None, "auto": False}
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


def test_contents_unused_filter_and_served_flag(client, staff):
    ai, real = contents_make(staff)
    spare = content_create(user=staff, image=image_upload(), origin="ai")
    _draft(staff, ai, real, day=date(2026, 12, 30), starts_in=timedelta(hours=3))
    client.force_login(staff)
    ids = [c["id"] for c in client.get("/api/backoffice/contents/", {"unused": "true"}).json()]
    assert ids == [spare.id]
    everything = client.get("/api/backoffice/contents/").json()
    assert len(everything) == 6
    assert {c["id"]: c["served"] for c in everything} == {**{c.id: True for c in [*ai, *real]}, spare.id: False}

    def count(params: dict) -> int:
        with CaptureQueriesContext(connection) as ctx:
            assert client.get("/api/backoffice/contents/", params).status_code == 200
        return len(ctx)

    small = count({"unused": "true"})
    for _ in range(5):
        content_create(user=staff, image=image_upload(), origin="real")
    assert count({"unused": "true"}) == small
