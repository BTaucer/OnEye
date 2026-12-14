import json

import pytest

from apps.contents.models import Report
from apps.game.services import round_close, round_start_voting
from apps.game.tests.helpers import contents_make, round_to_selection, round_to_voting, votes_cast
from apps.juries.selectors import jury_item_list

pytestmark = pytest.mark.django_db


@pytest.fixture
def players(make_user):
    return [make_user(f"p{i}@example.com") for i in range(1, 4)]


def get(client, user, url):
    client.force_login(user)
    return client.get(url)


def post(client, user, url, body=None):
    client.force_login(user)
    return client.post(url, body or {}, format="json")


def test_game_endpoints_need_consent(client, make_user):
    client.force_login(make_user("n@example.com", consented=False))
    for url in ("/api/game/today/", "/api/scores/leaderboard/", "/api/scores/me/", "/api/challenges/history/"):
        response = client.get(url)
        assert response.status_code == 403
        assert response.json()["message"] == "Potrebna je privola"


def test_anonymous_gets_401(client):
    assert client.get("/api/game/today/").status_code == 401


def test_today_without_challenge(client, player):
    data = get(client, player, "/api/game/today/").json()
    assert data["challenge"] is None
    assert data["tasks"] == []
    assert data["rank"] is None
    assert data["total_points"] == 0
    assert data["last_revealed_challenge_id"] is None


def test_selection_flow_never_leaks_origin(client, staff, players):
    ai, real = contents_make(staff)
    challenge = round_to_selection(staff, ai, real)
    p1 = players[0]

    today = get(client, p1, "/api/game/today/")
    assert today.status_code == 200
    body = today.json()
    assert body["challenge"]["status"] == "selection"
    assert body["my_submission"] is None
    assert [t["key"] for t in body["tasks"]] == ["select"]

    options = get(client, p1, f"/api/challenges/{challenge.id}/options/")
    assert options.status_code == 200
    assert {o["id"] for o in options.json()} == {c.id for c in ai}
    assert all(set(o) == {"id", "image_url"} for o in options.json())

    submit = post(client, p1, f"/api/challenges/{challenge.id}/submit/", {"content_id": ai[0].id})
    assert submit.status_code == 201
    assert set(submit.json()) == {"content_id", "image_url", "submitted_at"}
    assert post(client, p1, f"/api/challenges/{challenge.id}/submit/", {"content_id": ai[1].id}).status_code == 400
    assert post(client, players[1], f"/api/challenges/{challenge.id}/submit/", {"content_id": real[0].id}).status_code == 400

    today = get(client, p1, "/api/game/today/").json()
    assert today["my_submission"]["content_id"] == ai[0].id
    assert today["tasks"][0]["done"] is True
    for text in (json.dumps(today), json.dumps(options.json()), json.dumps(submit.json())):
        assert "origin" not in text

    # options are closed once voting starts
    round_start_voting(user=staff, challenge_id=challenge.id)
    assert get(client, p1, f"/api/challenges/{challenge.id}/options/").status_code == 400
    assert get(client, p1, f"/api/challenges/{challenge.id}/reveal/").status_code == 400


def test_draft_challenge_is_404_for_players(client, staff, player):
    from apps.game.tests.helpers import challenge_make

    ai, real = contents_make(staff)
    challenge = challenge_make(staff, ai, real)
    assert get(client, player, f"/api/challenges/{challenge.id}/options/").status_code == 404


def test_voting_flow_hides_origin_and_others_votes(client, staff, players):
    ai, real = contents_make(staff)
    p1, p2, p3 = players
    challenge = round_to_voting(staff, {p1: ai[0], p2: ai[1], p3: ai[1]}, ai, real)
    url = f"/api/challenges/{challenge.id}/jury/"

    response = get(client, p1, url)
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 3 and body["voted"] == 0
    assert all(set(i) == {"item_id", "image_url", "my_vote"} for i in body["items"])
    assert "origin" not in json.dumps(body)
    assert "content_id" not in json.dumps(body)

    item = body["items"][0]
    vote = post(client, p1, url + "vote/", {"item_id": item["item_id"], "decision": "accept", "confidence": 3})
    assert vote.status_code == 201
    assert vote.json() == {"item_id": item["item_id"], "decision": "accept"}
    assert post(client, p1, url + "vote/", {"item_id": item["item_id"], "decision": "reject"}).status_code == 400
    assert post(client, p1, url + "vote/", {"item_id": item["item_id"], "decision": "maybe"}).status_code == 400

    mine = get(client, p1, url).json()
    assert mine["voted"] == 1 and mine["items"][0]["my_vote"] == "accept"
    # another juror never sees p1's vote
    other = get(client, p2, url).json()
    assert all(i["my_vote"] is None for i in other["items"])
    today = get(client, p1, "/api/game/today/").json()
    assert today["jury_progress"] == {"voted": 1, "total": 3}
    assert today["is_juror"] is True
    assert get(client, p1, f"/api/challenges/{challenge.id}/reveal/").status_code == 400


def test_non_juror_gets_403(client, staff, players, make_user):
    ai, real = contents_make(staff)
    challenge = round_to_voting(staff, {players[0]: ai[0]}, ai, real)
    outsider = make_user("out@example.com")
    assert get(client, outsider, f"/api/challenges/{challenge.id}/jury/").status_code == 403
    item = jury_item_list(user=None, challenge_id=challenge.id).first()
    assert post(client, outsider, f"/api/challenges/{challenge.id}/jury/vote/", {"item_id": item.id, "decision": "accept"}).status_code == 403


def test_jury_report(client, staff, players, make_user):
    ai, real = contents_make(staff)
    challenge = round_to_voting(staff, {players[0]: ai[0]}, ai, real)
    item = jury_item_list(user=None, challenge_id=challenge.id).get(content=real[0])
    url = f"/api/challenges/{challenge.id}/jury/report/"

    assert post(client, players[0], url, {"item_id": item.id, "reason": "Neprimjereno"}).status_code == 201
    report = Report.objects.get()
    assert (report.content, report.user, report.challenge_id) == (real[0], players[0], challenge.id)
    assert post(client, make_user("out@example.com"), url, {"item_id": item.id, "reason": "x"}).status_code == 403
    assert post(client, players[0], url, {"item_id": 99999, "reason": "x"}).status_code == 404
    assert post(client, players[0], url, {"item_id": item.id}).status_code == 400


def test_reveal_shows_origin_only_after_close(client, staff, players):
    ai, real = contents_make(staff)
    p1, p2, p3 = players
    challenge = round_to_voting(staff, {p1: ai[0], p2: ai[0], p3: ai[1]}, ai, real)
    votes_cast(p1, challenge, {ai[1].id: "reject", real[0].id: "accept", real[1].id: "accept"})
    votes_cast(p2, challenge, {ai[1].id: "reject", real[0].id: "accept", real[1].id: "accept"})
    round_close(user=staff, challenge_id=challenge.id)

    response = get(client, p1, f"/api/challenges/{challenge.id}/reveal/")
    assert response.status_code == 200
    body = response.json()
    assert body["challenge"]["id"] == challenge.id
    by_origin = {}
    for item in body["items"]:
        assert set(item) == {
            "item_id", "image_url", "origin", "decision", "accept_count", "reject_count",
            "my_vote", "my_vote_correct", "i_submitted", "submitted_by_count",
        }
        by_origin.setdefault(item["origin"], []).append(item)
    assert len(by_origin["ai"]) == 2 and len(by_origin["real"]) == 2
    mine = [i for i in body["items"] if i["i_submitted"]]
    assert len(mine) == 1 and mine[0]["submitted_by_count"] == 2 and mine[0]["my_vote"] is None
    real_items = by_origin["real"]
    assert all(i["decision"] == "accepted" and i["my_vote"] == "accept" and i["my_vote_correct"] is True for i in real_items)
    rejected_ai = [i for i in by_origin["ai"] if not i["i_submitted"]][0]
    assert rejected_ai["my_vote_correct"] is True
    # p1: 3 juror points (reject ai1, accept both real); no player point (own pick got no votes)
    assert body["my_points"] == {"player": 0, "juror": 3, "total": 3}

    today = get(client, p1, "/api/game/today/").json()
    assert today["challenge"]["status"] == "revealed"
    assert today["tasks"] == []
    assert today["last_revealed_challenge_id"] == challenge.id
    assert today["total_points"] == 3 and today["rank"] == 1
    history = get(client, p1, "/api/challenges/history/").json()
    assert history == [{"id": challenge.id, "date": "2026-12-14", "title": "Dnevni izazov", "my_points": 3}]


def test_leaderboard_ranks_share_ties(client, staff, players):
    ai, real = contents_make(staff)
    p1, p2, p3 = players
    challenge = round_to_voting(staff, {p1: ai[0], p2: ai[1], p3: ai[1]}, ai, real)
    everything = {c.id: "accept" for c in ai + real}
    for user in players:
        votes_cast(user, challenge, everything)
    round_close(user=staff, challenge_id=challenge.id)
    # ai accepted: p1 +1 (ai0); p2, p3 +1 (ai1). Jurors: accept real is correct: +2 each. AI accepted -> wrong.
    from apps.scores.services import score_adjust

    score_adjust(user=staff, user_id=p1.id, challenge_id=challenge.id, points=5, reason="Bonus")

    rows = get(client, p2, "/api/scores/leaderboard/").json()
    assert [r["points"] for r in rows] == [8, 3, 3]
    assert [r["rank"] for r in rows] == [1, 2, 2]
    assert [r["is_me"] for r in rows if r["nickname"] == p2.nickname] == [True]
    row = rows[0]
    assert set(row) == {"rank", "nickname", "points", "challenges_played", "jury_accuracy", "fooled_count", "is_me"}
    assert row["challenges_played"] == 1 and row["fooled_count"] == 1
    # accuracy: p1 votes on majority items: accepted ai1, real0, real1 (ai0 is own) -> 2 of 3 correct
    assert row["jury_accuracy"] == pytest.approx(2 / 3)
    assert "email" not in json.dumps(rows)

    me = get(client, p2, "/api/scores/me/").json()
    assert me == {
        "total_points": 3, "rank": 2, "challenges_played": 1,
        "jury_accuracy": pytest.approx(2 / 3), "fooled_count": 1,
    }


def test_me_without_games(client, player):
    me = get(client, player, "/api/scores/me/").json()
    assert me == {"total_points": 0, "rank": None, "challenges_played": 0, "jury_accuracy": None, "fooled_count": 0}


def test_staff_juror_sees_only_own_votes(client, staff, players):
    """Staff may play; `visible_to(staff)` sees all rows, so 'my' lookups must still filter by user."""
    ai, real = contents_make(staff)
    p1, p2, _ = players
    challenge = round_to_voting(staff, {p1: ai[0], p2: ai[0], staff: ai[1]}, ai, real)
    everything_accept = {ai[0].id: "accept", ai[1].id: "accept", real[0].id: "accept", real[1].id: "accept"}
    votes_cast(p1, challenge, everything_accept)
    votes_cast(staff, challenge, {ai[0].id: "reject", real[0].id: "reject", real[1].id: "reject"})  # no double-vote false positive
    round_close(user=staff, challenge_id=challenge.id)
    body = get(client, staff, f"/api/challenges/{challenge.id}/reveal/").json()
    mine = {i["item_id"]: i["my_vote"] for i in body["items"]}
    assert sorted(v for v in mine.values() if v) == ["reject", "reject", "reject"]
