import json

import pytest

from apps.contents.models import Report
from apps.contents.services import content_remove
from apps.game.services import content_pool_clear, round_close
from apps.game.tests.helpers import challenge_make, contents_make, play, round_played, round_to_open, votes_cast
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
    assert data["progress"] is None
    assert not {"is_juror", "jury_progress", "tasks"} & set(data)
    assert data["rank"] is None
    assert data["total_points"] == 0
    assert data["last_revealed_challenge_id"] is None


def test_play_flow_never_leaks_origin(client, staff, players):
    ai, real = contents_make(staff)
    challenge = round_to_open(staff, ai, real)
    p1 = players[0]
    base = f"/api/challenges/{challenge.id}"

    today = get(client, p1, "/api/game/today/").json()
    assert today["challenge"]["status"] == "open"
    assert set(today["challenge"]) == {"id", "date", "title", "status", "opens_at", "closes_at"}
    assert today["progress"] == {"voted": 0, "total": 5}
    assert today["step"] == {"key": "vote", "deadline": today["challenge"]["closes_at"]}

    jury = get(client, p1, base + "/jury/").json()
    assert jury["total"] == 5 and jury["voted"] == 0
    assert all(set(i) == {"item_id", "image_url", "my_vote"} for i in jury["items"])
    for item in jury["items"]:
        assert post(client, p1, base + "/jury/vote/", {"item_id": item["item_id"], "decision": "accept"}).status_code == 201

    options = get(client, p1, base + "/options/")
    assert options.status_code == 200
    assert {o["id"] for o in options.json()} == {c.id for c in ai}
    assert all(set(o) == {"id", "image_url"} for o in options.json())

    submit = post(client, p1, base + "/submit/", {"content_id": ai[0].id})
    assert submit.status_code == 201
    assert set(submit.json()) == {"content_id", "image_url", "submitted_at"}
    assert post(client, p1, base + "/submit/", {"content_id": ai[1].id}).status_code == 400

    today = get(client, p1, "/api/game/today/").json()
    assert today["my_submission"]["content_id"] == ai[0].id
    assert today["step"]["key"] == "done"
    for text in (json.dumps(today), json.dumps(jury), json.dumps(options.json()), json.dumps(submit.json())):
        assert "origin" not in text

    assert get(client, p1, base + "/reveal/").status_code == 400  # not revealed yet


def test_draft_challenge_is_404_for_players(client, staff, player):
    ai, real = contents_make(staff)
    challenge = challenge_make(staff, ai, real)
    assert get(client, player, f"/api/challenges/{challenge.id}/options/").status_code == 404
    assert get(client, player, f"/api/challenges/{challenge.id}/jury/").status_code == 404
    assert get(client, player, f"/api/challenges/{challenge.id}/my-result/").status_code == 404


def test_voting_hides_others_votes(client, staff, players):
    ai, real = contents_make(staff)
    p1, p2, p3 = players[:3]
    challenge = round_to_open(staff, ai, real)
    url = f"/api/challenges/{challenge.id}/jury/"
    body = get(client, p1, url).json()
    item = body["items"][0]
    vote = post(client, p1, url + "vote/", {"item_id": item["item_id"], "decision": "accept", "confidence": 3})
    assert vote.status_code == 201
    assert vote.json() == {"item_id": item["item_id"], "decision": "accept"}
    assert post(client, p1, url + "vote/", {"item_id": item["item_id"], "decision": "reject"}).status_code == 400
    assert post(client, p1, url + "vote/", {"item_id": item["item_id"], "decision": "maybe"}).status_code == 400

    mine = get(client, p1, url).json()
    assert mine["voted"] == 1 and mine["items"][0]["my_vote"] == "accept"
    other = get(client, p2, url).json()  # nobody else sees p1's vote
    assert all(i["my_vote"] is None for i in other["items"])
    assert get(client, p1, "/api/game/today/").json()["progress"] == {"voted": 1, "total": 5}


def test_jury_report(client, staff, players, make_user):
    ai, real = contents_make(staff)
    challenge = round_to_open(staff, ai, real)
    item = jury_item_list(user=None, challenge_id=challenge.id).get(content=real[0])
    url = f"/api/challenges/{challenge.id}/jury/report/"

    assert post(client, players[0], url, {"item_id": item.id, "reason": "Neprimjereno"}).status_code == 201
    report = Report.objects.get()
    assert (report.content, report.user, report.challenge_id) == (real[0], players[0], challenge.id)
    assert post(client, players[0], url, {"item_id": 99999, "reason": "x"}).status_code == 404
    assert post(client, players[0], url, {"item_id": item.id}).status_code == 400


def test_reveal_shows_origin_only_after_close(client, staff, players):
    ai, real = contents_make(staff)
    p1, p2, p3 = players
    challenge = round_played(staff, {p1: ai[0], p2: ai[0], p3: ai[1]}, ai, real, accept={*real})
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
    assert len(by_origin["ai"]) == 3 and len(by_origin["real"]) == 2
    mine = [i for i in body["items"] if i["i_submitted"]]
    assert len(mine) == 1 and mine[0]["submitted_by_count"] == 2 and mine[0]["my_vote"] == "reject"
    assert all(i["decision"] == "accepted" and i["my_vote"] == "accept" and i["my_vote_correct"] is True for i in by_origin["real"])
    assert all(i["decision"] == "rejected" and i["my_vote_correct"] is True for i in by_origin["ai"])
    # p1: 5 juror points (every vote was right), no player point (the pick was rejected)
    assert body["my_points"] == {"player": 0, "juror": 5, "total": 5}

    today = get(client, p1, "/api/game/today/").json()
    assert today["challenge"]["status"] == "revealed"
    assert today["progress"] is None
    assert today["step"] == {"key": "results", "deadline": None}
    assert today["last_revealed_challenge_id"] == challenge.id
    assert today["total_points"] == 5 and today["rank"] == 1
    history = get(client, p1, "/api/challenges/history/").json()
    assert history == [{"id": challenge.id, "date": "2026-12-14", "title": "Dnevni izazov", "my_points": 5}]


def test_leaderboard_ranks_share_ties(client, staff, players):
    ai, real = contents_make(staff)
    p1, p2, p3 = players
    challenge = round_played(staff, {p1: ai[0], p2: ai[1], p3: ai[1]}, ai, real, accept={*ai, *real})
    round_close(user=staff, challenge_id=challenge.id)
    # every image accepted: pickers p1 +1 (ai0), p2 and p3 +1 (ai1); jurors +2 each (the two real images)
    from apps.scores.services import score_adjust

    score_adjust(user=staff, user_id=p1.id, challenge_id=challenge.id, points=5, reason="Bonus")

    board = get(client, p2, "/api/scores/leaderboard/").json()
    assert (board["month"], board["is_previous_month"]) == ("2026-12", False)
    rows = board["rows"]
    assert [r["points"] for r in rows] == [8, 3, 3]
    assert [r["rank"] for r in rows] == [1, 2, 2]
    assert [r["is_me"] for r in rows if r["nickname"] == p2.nickname] == [True]
    row = rows[0]
    assert set(row) == {"rank", "nickname", "points", "challenges_played", "jury_accuracy", "fooled_count", "is_me"}
    assert row["challenges_played"] == 1 and row["fooled_count"] == 1
    assert row["jury_accuracy"] == pytest.approx(2 / 5)  # accepted all 5 items; only the 2 real ones were right
    assert "email" not in json.dumps(rows)

    me = get(client, p2, "/api/scores/me/").json()
    assert me == {
        "total_points": 3, "rank": 2, "challenges_played": 1,
        "jury_accuracy": pytest.approx(2 / 5), "fooled_count": 1,
    }


def test_me_without_games(client, player):
    me = get(client, player, "/api/scores/me/").json()
    assert me == {"total_points": 0, "rank": None, "challenges_played": 0, "jury_accuracy": None, "fooled_count": 0}


def test_player_sees_only_own_votes(client, staff, players):
    """`visible_to` of a user may see all rows, so 'my' lookups must still filter by user."""
    ai, real = contents_make(staff)
    p1, p2, p3 = players
    challenge = round_to_open(staff, ai, real)
    everything = [*ai, *real]
    play(p1, challenge, {c.id: "accept" for c in everything}, ai[0])
    play(p3, challenge, {c.id: "reject" for c in everything}, ai[1])
    round_close(user=staff, challenge_id=challenge.id)
    body = get(client, p3, f"/api/challenges/{challenge.id}/reveal/").json()
    assert sorted(i["my_vote"] for i in body["items"]) == ["reject"] * 5


def _opts(client, user, challenge):
    response = get(client, user, f"/api/challenges/{challenge.id}/options/")
    assert response.status_code == 200
    return {o["id"] for o in response.json()}


def test_pick_options_skip_removed_images_but_never_run_out(client, staff, players):
    """PLAN section 12: removed images are not offered, unless fewer than 2 would be left; options and submit agree."""
    ai, real = contents_make(staff, ai=4, real=2)
    challenge = round_to_open(staff, ai, real)
    p1 = players[0]
    votes_cast(p1, challenge, {c.id: "accept" for c in [*ai, *real]})

    content_remove(user=staff, content_id=ai[0].id)
    assert _opts(client, p1, challenge) == {c.id for c in ai[1:]}
    assert post(client, p1, f"/api/challenges/{challenge.id}/submit/", {"content_id": ai[0].id}).status_code == 400

    content_remove(user=staff, content_id=ai[1].id)
    content_remove(user=staff, content_id=ai[2].id)  # only one left: everything of the round is offered again
    assert _opts(client, p1, challenge) == {c.id for c in ai}
    removed_pick = post(client, p1, f"/api/challenges/{challenge.id}/submit/", {"content_id": ai[0].id})
    assert removed_pick.status_code == 201


def test_pick_options_after_remove_all(client, staff, players):
    ai, real = contents_make(staff, ai=4, real=2)
    challenge = round_to_open(staff, ai, real)
    votes_cast(players[0], challenge, {c.id: "reject" for c in [*ai, *real]})
    content_pool_clear(user=staff)
    assert _opts(client, players[0], challenge) == {c.id for c in ai}
    assert post(client, players[0], f"/api/challenges/{challenge.id}/submit/", {"content_id": ai[3].id}).status_code == 201
