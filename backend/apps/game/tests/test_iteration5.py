"""Iteration 5: monthly leaderboard, live daily board (PLAN section 11)."""

import random
from datetime import date, datetime

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from apps.game.services import pick_submit, round_close
from apps.game.tests.helpers import contents_make, round_played, round_to_open, votes_cast
from apps.juries.selectors import jury_item_list_for_player
from apps.juries.services import vote_create
from apps.scores.models import ScoreEntry
from apps.scores.selectors import DAILY_BOARD_MIN, score_daily_board_get, score_month_get
from apps.scores.services import score_adjust

pytestmark = pytest.mark.django_db


@pytest.fixture
def clock(monkeypatch):
    def set_to(year: int, month: int, day: int, hour: int = 12) -> None:
        now = timezone.make_aware(datetime(year, month, day, hour))
        monkeypatch.setattr(timezone, "now", lambda: now)

    return set_to


def get(client, user, url):
    client.force_login(user)
    response = client.get(url)
    assert response.status_code == 200, response.content
    return response.json()


def _users(make_user, n: int, prefix: str = "u") -> list:
    return [make_user(f"{prefix}{i}@example.com") for i in range(n)]


def _revealed(staff, user, ai, real, day: date):
    """A closed round dated `day` in which `user` picked ai[0] and accepted everything."""
    challenge = round_played(staff, {user: ai[0]}, ai, real, accept={*ai, *real}, day=day)
    return round_close(user=staff, challenge_id=challenge.id)


# --- monthly board ----------------------------------------------------------------------------------------------------


def test_month_boundaries_by_challenge_date(client, staff, make_user, clock):
    ai, real = contents_make(staff)
    a, b = _users(make_user, 2)
    clock(2026, 12, 15)
    _revealed(staff, a, ai, real, date(2026, 11, 30))  # last day of the previous month
    _revealed(staff, a, ai, real, date(2026, 12, 1))  # first day of this month
    _revealed(staff, b, ai, real, date(2027, 1, 1))  # next month (revealed early by an admin)
    board = get(client, a, "/api/scores/leaderboard/")
    assert (board["month"], board["is_previous_month"]) == ("2026-12", False)
    assert [(r["nickname"], r["points"], r["challenges_played"]) for r in board["rows"]] == [(a.nickname, 3, 1)]
    # the all-time numbers keep both rounds of a
    me = get(client, a, "/api/scores/me/")
    assert me["total_points"] == 6 and me["challenges_played"] == 2 and me["rank"] == 1
    today = get(client, a, "/api/game/today/")
    assert today["total_points"] == 6 and today["rank"] == 1
    assert [(r["nickname"], r["points"]) for r in today["leaderboard_top"]] == [(a.nickname, 3)]


def test_year_boundary_shows_previous_month_until_first_revealed_round(client, staff, make_user, clock):
    ai, real = contents_make(staff)
    a, b = _users(make_user, 2)
    clock(2027, 1, 3)
    _revealed(staff, a, ai, real, date(2026, 12, 31))
    board = get(client, a, "/api/scores/leaderboard/")
    assert (board["month"], board["is_previous_month"]) == ("2026-12", True)
    assert [r["nickname"] for r in board["rows"]] == [a.nickname]
    today = get(client, a, "/api/game/today/")
    assert [r["nickname"] for r in today["leaderboard_top"]] == [a.nickname] and today["rank"] == 1

    round_to_open(staff, ai, real, day=date(2027, 1, 3))  # open, not revealed: still the old month
    assert score_month_get()["is_previous_month"] is True
    _revealed(staff, b, ai, real, date(2027, 1, 2))
    board = get(client, a, "/api/scores/leaderboard/")
    assert (board["month"], board["is_previous_month"]) == ("2027-01", False)
    assert [r["nickname"] for r in board["rows"]] == [b.nickname]
    assert get(client, a, "/api/game/today/")["rank"] is None  # a has nothing in January


def test_very_first_month_without_data(client, player, clock):
    clock(2027, 1, 3)
    board = get(client, player, "/api/scores/leaderboard/")
    assert board == {"month": "2027-01", "is_previous_month": False, "rows": []}
    assert get(client, player, "/api/game/today/")["leaderboard_top"] == []


def test_month_has_a_gap_before_the_previous_month(client, staff, make_user, clock):
    ai, real = contents_make(staff)
    (a,) = _users(make_user, 1)
    _revealed(staff, a, ai, real, date(2026, 10, 5))
    clock(2026, 12, 15)
    board = get(client, a, "/api/scores/leaderboard/")
    assert (board["month"], board["is_previous_month"], board["rows"]) == ("2026-12", False, [])


def test_adjustments_count_in_their_month_and_stats_are_monthly(client, staff, make_user, clock):
    ai, real = contents_make(staff)
    a, b = _users(make_user, 2)
    clock(2026, 12, 15)
    nov = _revealed(staff, a, ai, real, date(2026, 11, 20))
    dec = round_played(staff, {a: ai[1], b: ai[1]}, ai, real, accept={*ai, *real}, day=date(2026, 12, 2))
    round_close(user=staff, challenge_id=dec.id)
    score_adjust(user=staff, user_id=b.id, challenge_id=dec.id, points=10, reason="Bonus")
    score_adjust(user=staff, user_id=b.id, challenge_id=nov.id, points=100, reason="Stari mjesec")
    rows = get(client, a, "/api/scores/leaderboard/")["rows"]
    assert [(r["nickname"], r["points"], r["rank"]) for r in rows] == [(b.nickname, 13, 1), (a.nickname, 3, 2)]
    row_a = rows[1]
    assert (row_a["challenges_played"], row_a["fooled_count"]) == (1, 1)
    assert row_a["jury_accuracy"] == pytest.approx(2 / 5)  # only the December votes
    # b only has the adjustment in November: not on the November board, all-time points include it
    assert get(client, b, "/api/scores/me/")["total_points"] == 113


def test_staff_and_banned_are_not_on_the_monthly_board(client, staff, make_user, clock):
    ai, real = contents_make(staff)
    a, banned = _users(make_user, 2)
    clock(2026, 12, 15)
    challenge = round_played(staff, {a: ai[0], banned: ai[0]}, ai, real, day=date(2026, 12, 3))
    round_close(user=staff, challenge_id=challenge.id)
    ScoreEntry.objects.create(user=staff, challenge=challenge, role="adjustment", points=50, reason="x")  # layers: allow test
    banned.is_active = False
    banned.save(update_fields=["is_active"])
    rows = get(client, a, "/api/scores/leaderboard/")["rows"]
    assert [r["nickname"] for r in rows] == [a.nickname]


# --- live daily board ----------------------------------------------------------------------------------------------------


def _open_round(staff, n_ai: int = 4, n_real: int = 4):
    ai, real = contents_make(staff, ai=n_ai, real=n_real)
    return round_to_open(staff, ai, real), ai, real


def _decisions(ai, real, *, accept) -> dict:
    return {c.id: "accept" if c.id in {a.id for a in accept} else "reject" for c in [*ai, *real]}


def _finish(user, challenge, decisions, pick) -> None:
    votes_cast(user, challenge, decisions)
    pick_submit(user=user, challenge_id=challenge.id, content_id=pick.id)


def test_no_round_open(client, player):
    assert get(client, player, "/api/scores/leaderboard/today/") == {
        "challenge_id": None, "finished": 0, "required": DAILY_BOARD_MIN, "rows": []
    }


def test_no_rows_before_five_finished_players(client, staff, make_user):
    challenge, ai, real = _open_round(staff)
    users = _users(make_user, 6)
    decisions = _decisions(ai, real, accept=real)
    for user in users[:4]:
        _finish(user, challenge, decisions, ai[0])
    votes_cast(users[4], challenge, decisions)  # judged everything, did not pick: not finished
    for item in list(jury_item_list_for_player(user=users[5], challenge_id=challenge.id))[:2]:  # partial
        vote_create(user=users[5], challenge_id=challenge.id, item_id=item.id, decision="accept")
    body = get(client, users[0], "/api/scores/leaderboard/today/")
    assert body == {"challenge_id": challenge.id, "finished": 4, "required": 5, "rows": []}
    pick_submit(user=users[4], challenge_id=challenge.id, content_id=ai[0].id)
    body = get(client, users[0], "/api/scores/leaderboard/today/")
    assert body["finished"] == 5 and len(body["rows"]) == 5
    assert set(body["rows"][0]) == {"rank", "nickname", "points", "is_me"}
    assert [r["is_me"] for r in body["rows"] if r["nickname"] == users[0].nickname] == [True]


def test_staff_and_banned_are_neither_listed_nor_counted(client, staff, make_user):
    challenge, ai, real = _open_round(staff)
    users = _users(make_user, 7)
    decisions = _decisions(ai, real, accept=real)
    for user in users:
        _finish(user, challenge, decisions, ai[0])
    users[5].is_staff = True
    users[5].save(update_fields=["is_staff"])
    users[6].is_active = False
    users[6].save(update_fields=["is_active"])
    body = get(client, users[0], "/api/scores/leaderboard/today/")
    assert body["finished"] == 5
    assert {r["nickname"] for r in body["rows"]} == {u.nickname for u in users[:5]}
    users[4].is_active = False
    users[4].save(update_fields=["is_active"])
    assert get(client, users[0], "/api/scores/leaderboard/today/") == {
        "challenge_id": challenge.id, "finished": 4, "required": 5, "rows": []
    }


def test_ties_share_a_rank_and_then_sort_by_nickname(client, staff, make_user):
    challenge, ai, real = _open_round(staff)
    users = _users(make_user, 6)
    accept_all = _decisions(ai, real, accept=[*ai, *real])
    for user in users[:3]:  # the fooled majority: every image accepted -> real images right, ai picks score
        _finish(user, challenge, accept_all, ai[0])
    for user in users[3:5]:
        _finish(user, challenge, accept_all, ai[1])
    _finish(users[5], challenge, accept_all, ai[2])
    board = get(client, users[0], "/api/scores/leaderboard/today/")["rows"]
    assert all(r["points"] == 5 for r in board)  # 4 correct jury votes on real + the pick
    assert [r["rank"] for r in board] == [1] * 6
    assert [r["nickname"] for r in board] == sorted(r["nickname"] for r in board)
    # a seventh player accepts an AI image (wrong) and rejects two real images (wrong): 3 points, rank 7
    extra = _users(make_user, 1, prefix="x")[0]
    mixed = {**accept_all, real[0].id: "reject", real[1].id: "reject"}
    _finish(extra, challenge, mixed, ai[0])
    board = get(client, users[0], "/api/scores/leaderboard/today/")["rows"]
    assert [r["rank"] for r in board] == [1, 1, 1, 1, 1, 1, 7]
    assert board[-1]["nickname"] == extra.nickname and board[-1]["points"] == 3


def test_live_points_can_go_down(client, staff, make_user):
    challenge, ai, real = _open_round(staff)
    first = _users(make_user, 5)
    decisions = _decisions(ai, real, accept=real)  # truth: reject AI, accept real
    for user in first:
        _finish(user, challenge, decisions, ai[0])
    before = {r["nickname"]: r["points"] for r in get(client, first[0], "/api/scores/leaderboard/today/")["rows"]}
    assert set(before.values()) == {8}  # eight right votes; the picked image is rejected, so no pick point
    late = _users(make_user, 5, prefix="late")
    wrong = _decisions(ai, real, accept=[*ai, *real])
    for user in late:  # five players accept the AI images too: they tie, so those items lose their majority
        votes_cast(user, challenge, wrong)
    after = {r["nickname"]: r["points"] for r in get(client, first[0], "/api/scores/leaderboard/today/")["rows"]}
    assert set(after) == set(before) and set(after.values()) == {4}


def test_live_board_just_before_closing_equals_the_ledger_after_closing(client, staff, make_user):
    rng = random.Random(7)
    challenge, ai, real = _open_round(staff)
    users = _users(make_user, 12)
    contents = [*ai, *real]
    finished = users[:9]
    for user in finished:
        decisions = {c.id: rng.choice(["accept", "reject"]) for c in contents}
        _finish(user, challenge, decisions, rng.choice(ai))
    for user in users[9:11]:  # judged everything, did not pick: their votes still count for the majority
        votes_cast(user, challenge, {c.id: rng.choice(["accept", "reject"]) for c in contents})
    for item in jury_item_list_for_player(user=users[11], challenge_id=challenge.id):  # one lone vote
        vote_create(user=users[11], challenge_id=challenge.id, item_id=item.id, decision="reject")
        break
    live = {r["nickname"]: r["points"] for r in get(client, users[0], "/api/scores/leaderboard/today/")["rows"]}
    assert len(live) == 9
    round_close(user=staff, challenge_id=challenge.id)
    ledger = {}
    for entry in ScoreEntry.objects.filter(challenge=challenge).select_related("user"):  # layers: allow test
        ledger[entry.user.nickname] = ledger.get(entry.user.nickname, 0) + entry.points
    assert live == {user.nickname: ledger.get(user.nickname, 0) for user in finished}
    assert any(points > 0 for points in live.values())
    assert score_daily_board_get()["challenge_id"] is None  # closed: no live board any more


def test_daily_board_query_count_is_constant(client, staff, make_user):
    challenge, ai, real = _open_round(staff)
    decisions = _decisions(ai, real, accept=real)

    def count(user) -> int:
        client.force_login(user)
        with CaptureQueriesContext(connection) as ctx:
            assert client.get("/api/scores/leaderboard/today/").status_code == 200
        return len(ctx)

    users = _users(make_user, 5)
    for user in users:
        _finish(user, challenge, decisions, ai[0])
    small = count(users[0])
    for user in _users(make_user, 6, prefix="more"):
        _finish(user, challenge, decisions, ai[1])
    assert count(users[0]) == small


def test_daily_board_needs_consent(client, make_user):
    client.force_login(make_user("n@example.com", consented=False))
    assert client.get("/api/scores/leaderboard/today/").status_code == 403
