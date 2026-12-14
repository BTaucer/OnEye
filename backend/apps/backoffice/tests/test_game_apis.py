from datetime import timedelta

import pytest
from django.utils import timezone

from apps.contents.services import content_create
from apps.contents.tests.helpers import image_upload
from apps.game.tests.helpers import contents_make, round_to_voting, votes_cast

pytestmark = pytest.mark.django_db


def payload(ai, real, **extra) -> dict:
    now = timezone.now()
    return {
        "date": "2026-12-20",
        "title": "Novi izazov",
        "ai_option_ids": [c.id for c in ai],
        "real_content_ids": [c.id for c in real],
        "selection_starts_at": (now - timedelta(hours=1)).isoformat(),
        "selection_ends_at": (now + timedelta(hours=1)).isoformat(),
        "voting_ends_at": (now + timedelta(hours=2)).isoformat(),
        "jury_size": 3,
        **extra,
    }


def test_staff_only(client, player):
    client.force_login(player)
    for url in ("dashboard/", "challenges/", "users/1/stats/"):
        assert client.get(f"/api/backoffice/{url}").status_code == 403
    assert client.post("/api/backoffice/challenges/create/", {}, format="json").status_code == 403
    assert client.post(f"/api/backoffice/users/{player.id}/adjust-points/", {}, format="json").status_code == 403


def test_challenge_lifecycle_via_api(client, staff, make_user):
    ai, real = contents_make(staff)
    client.force_login(staff)

    created = client.post("/api/backoffice/challenges/create/", payload(ai, real), format="json")
    assert created.status_code == 201, created.content
    body = created.json()
    assert body["status"] == "draft"
    assert sorted(body["ai_option_ids"]) == sorted(c.id for c in ai)
    cid = body["id"]

    updated = client.post(f"/api/backoffice/challenges/{cid}/update/", {"title": "Preimenovan"}, format="json")
    assert updated.status_code == 200 and updated.json()["title"] == "Preimenovan"

    assert client.post(f"/api/backoffice/challenges/{cid}/start-voting/").status_code == 400
    opened = client.post(f"/api/backoffice/challenges/{cid}/open/")
    assert opened.status_code == 200 and opened.json()["status"] == "selection"
    assert client.post(f"/api/backoffice/challenges/{cid}/update/", {"title": "x"}, format="json").status_code == 400

    player = make_user("igrac@example.com")
    client.force_login(player)
    assert client.post(f"/api/challenges/{cid}/submit/", {"content_id": ai[0].id}, format="json").status_code == 201

    client.force_login(staff)
    voting = client.post(f"/api/backoffice/challenges/{cid}/start-voting/").json()
    assert voting["status"] == "voting"
    assert voting["submissions"] == 1
    assert voting["jurors"] == [{"nickname": player.nickname, "voted": 0, "total": 2}]  # own pick excluded
    assert len(voting["items"]) == 3 and {"origin", "content_id"} <= set(voting["items"][0])

    closed = client.post(f"/api/backoffice/challenges/{cid}/close/")
    assert closed.status_code == 200 and closed.json()["status"] == "revealed"
    assert client.post(f"/api/backoffice/challenges/{cid}/close/").status_code == 200  # idempotent

    listing = client.get("/api/backoffice/challenges/").json()
    assert len(listing) == 1
    row = listing[0]
    assert {k: row[k] for k in ("id", "date", "title", "status", "submissions", "jurors", "votes")} == {
        "id": cid, "date": "2026-12-20", "title": "Preimenovan", "status": "revealed",
        "submissions": 1, "jurors": 1, "votes": 0,
    }
    assert {"selection_starts_at", "selection_ends_at", "voting_ends_at"} <= set(row)


def test_challenge_validation_errors(client, staff):
    ai, real = contents_make(staff)
    client.force_login(staff)
    url = "/api/backoffice/challenges/create/"
    assert client.post(url, payload(real, real), format="json").status_code == 400  # real as AI option
    assert client.post(url, payload(ai, ai), format="json").status_code == 400  # AI as real
    removed = content_create(user=staff, image=image_upload(), origin="ai")
    from apps.contents.services import content_remove

    content_remove(user=staff, content_id=removed.id)
    assert client.post(url, payload([removed], real), format="json").status_code == 400
    swapped = payload(ai, real, selection_ends_at=payload(ai, real)["voting_ends_at"], voting_ends_at=payload(ai, real)["selection_ends_at"])
    assert client.post(url, swapped, format="json").status_code == 400
    assert client.post(url, payload(ai, real), format="json").status_code == 201
    assert client.post(url, payload(ai, real), format="json").status_code == 400  # date unique


def test_dashboard_stats_and_adjust_points(client, staff, make_user):
    ai, real = contents_make(staff)
    p1, p2 = make_user("p1@example.com"), make_user("p2@example.com")
    challenge = round_to_voting(staff, {p1: ai[0], p2: ai[1]}, ai, real, jury_size=2)
    votes_cast(p1, challenge, {ai[1].id: "reject", real[0].id: "accept", real[1].id: "accept"})
    client.force_login(staff)

    dash = client.get("/api/backoffice/dashboard/").json()
    assert dash["users_total"] == 3
    assert dash["challenge"] == {
        "id": challenge.id, "title": "Dnevni izazov", "status": "voting",
        "submissions": 2, "votes": 3, "jurors_done": 1, "jurors_total": 2,
    }

    url = f"/api/backoffice/users/{p1.id}/adjust-points/"
    assert client.post(url, {"challenge_id": challenge.id, "points": 3}, format="json").status_code == 400
    assert client.post(url, {"challenge_id": challenge.id, "points": 3, "reason": " "}, format="json").status_code == 400
    ok = client.post(url, {"challenge_id": challenge.id, "points": 3, "reason": "Ručna ispravka"}, format="json")
    assert ok.status_code == 201
    assert ok.json()["points"] == 3
    assert client.get(f"/api/backoffice/users/{p1.id}/stats/").json() == {"points": 3, "challenges_played": 0}
    assert client.get("/api/backoffice/users/99999/stats/").status_code == 404
