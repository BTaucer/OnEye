"""Iteration 4: play alone at any time (judge, pick, own result), no phases, no jury sampling."""

import json
from datetime import timedelta

import pytest
from django.core.management import call_command
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from apps.challenges.models import Challenge
from apps.challenges.services import challenge_update
from apps.contents.models import Content
from apps.core.exceptions import ApplicationError
from apps.game.selectors import my_result_get, option_list_get
from apps.game.services import pick_submit, round_advance_due, round_close, round_open
from apps.game.tests.helpers import challenge_make, contents_make, play, round_played, round_to_open, votes_cast
from apps.juries.models import JuryItem, Vote
from apps.juries.selectors import jury_item_base_list, jury_item_list, jury_progress_get
from apps.juries.services import jury_items_create, vote_create
from apps.scores.selectors import score_stats_list

pytestmark = pytest.mark.django_db

JUDGE_FIRST = "Najprije ocijeni sve slike."


def get(client, user, url):
    client.force_login(user)
    return client.get(url)


def post(client, user, url, body=None):
    client.force_login(user)
    return client.post(url, body or {}, format="json")


def _items(challenge) -> dict:
    """content id -> item, as the system sees them."""
    return {item.content_id: item for item in jury_item_list(user=None, challenge_id=challenge.id)}


def test_order_is_enforced(client, staff, player):
    ai, real = contents_make(staff)
    challenge = round_to_open(staff, ai, real)
    base = f"/api/challenges/{challenge.id}"

    for response in (
        get(client, player, base + "/options/"),
        post(client, player, base + "/submit/", {"content_id": ai[0].id}),
        get(client, player, base + "/my-result/"),
    ):
        assert response.status_code == 400
        assert response.json()["message"] == JUDGE_FIRST
    with pytest.raises(ApplicationError, match=JUDGE_FIRST):
        option_list_get(user=player, challenge_id=challenge.id)
    with pytest.raises(ApplicationError, match=JUDGE_FIRST):
        pick_submit(user=player, challenge_id=challenge.id, content_id=ai[0].id)
    with pytest.raises(ApplicationError, match=JUDGE_FIRST):
        my_result_get(user=player, challenge_id=challenge.id)

    items = list(jury_item_list(user=None, challenge_id=challenge.id))
    for item in items[:-1]:  # one image short is still "not judged"
        vote_create(user=player, challenge_id=challenge.id, item_id=item.id, decision="accept")
    assert get(client, player, base + "/options/").status_code == 400
    assert post(client, player, base + "/submit/", {"content_id": ai[0].id}).status_code == 400
    assert jury_progress_get(user=player, challenge_id=challenge.id) == {"voted": 4, "total": 5, "done": False}

    vote_create(user=player, challenge_id=challenge.id, item_id=items[-1].id, decision="accept")
    assert jury_progress_get(user=player, challenge_id=challenge.id) == {"voted": 5, "total": 5, "done": True}
    assert get(client, player, base + "/options/").status_code == 200
    early = get(client, player, base + "/my-result/")  # judged, but not picked yet
    assert early.status_code == 400 and early.json()["message"] == "Najprije odaberi sliku."
    assert post(client, player, base + "/submit/", {"content_id": ai[0].id}).status_code == 201
    assert get(client, player, base + "/my-result/").status_code == 200


def test_my_result_has_origin_only_for_the_finished_player(client, staff, make_user):
    ai, real = contents_make(staff)
    challenge = round_to_open(staff, ai, real)
    finished, other = make_user("a@example.com"), make_user("b@example.com")
    decisions = {ai[0].id: "reject", ai[1].id: "accept", ai[2].id: "reject", real[0].id: "accept", real[1].id: "reject"}
    play(finished, challenge, decisions, ai[1])
    votes_cast(other, challenge, decisions)  # judged, not picked: no result yet

    body = get(client, finished, f"/api/challenges/{challenge.id}/my-result/").json()
    assert set(body) == {"items", "correct", "total"}
    assert (body["correct"], body["total"]) == (3, 5)  # ai0 right, ai1 wrong, ai2 right, real0 right, real1 wrong
    by_item = {item.id: item for item in _items(challenge).values()}
    assert [by_item[i["item_id"]].position for i in body["items"]] == [1, 2, 3, 4, 5]  # same order as judging
    for row in body["items"]:
        assert set(row) == {"item_id", "image_url", "origin", "my_vote", "my_vote_correct", "i_submitted"}
        content = by_item[row["item_id"]].content
        assert row["origin"] == content.origin
        assert row["my_vote"] == decisions[content.id]
        assert row["my_vote_correct"] == ((row["my_vote"] == "accept") == (content.origin == "real"))
        assert row["i_submitted"] == (content.id == ai[1].id)
    assert get(client, other, f"/api/challenges/{challenge.id}/my-result/").status_code == 400
    # no counts and no majority in the own result
    assert not {"accept_count", "reject_count", "decision"} & set(body["items"][0])


def test_no_origin_before_the_pick_step(client, staff, player):
    ai, real = contents_make(staff)
    challenge = round_to_open(staff, ai, real)
    base = f"/api/challenges/{challenge.id}"
    texts = [json.dumps(get(client, player, "/api/game/today/").json())]
    jury = get(client, player, base + "/jury/").json()
    texts.append(json.dumps(jury))
    for item in jury["items"]:
        post(client, player, base + "/jury/vote/", {"item_id": item["item_id"], "decision": "accept"})
    texts.append(json.dumps(get(client, player, base + "/options/").json()))
    texts.append(json.dumps(get(client, player, "/api/game/today/").json()))
    for text in texts:
        assert "origin" not in text and "content_id" not in text


def test_closing_counts_votes_of_players_who_did_not_finish(staff, make_user):
    ai, real = contents_make(staff)
    p1, p2, p3 = make_user("p1@example.com"), make_user("p2@example.com"), make_user("p3@example.com")
    challenge = round_to_open(staff, ai, real)
    everything = {c.id: "accept" for c in [*ai, *real]}
    play(p1, challenge, everything, ai[0])
    items = _items(challenge)
    for content in real:  # p2 judged only the real images and never picked
        vote_create(user=p2, challenge_id=challenge.id, item_id=items[content.id].id, decision="accept")
    # p3 did nothing

    round_close(user=staff, challenge_id=challenge.id)
    stats = {u.id: u for u in score_stats_list(user=None)}
    assert stats[p1.id].points == 3  # two correct votes on real images, plus the pick that was accepted
    assert stats[p2.id].points == 2 and stats[p2.id].challenges_played == 1  # played = voted
    assert stats[p3.id].points == 0 and stats[p3.id].challenges_played == 0
    assert JuryItem.objects.get(content=real[0], challenge=challenge).accept_count == 2  # layers: allow test


def test_round_open_adds_only_missing_items(staff, make_user):
    ai, real = contents_make(staff)
    challenge = challenge_make(staff, ai, real)
    user = make_user("p1@example.com")
    # what a migrated round looks like: two items (one picked AI, one real), with a vote on each
    jury_items_create(user=None, challenge_id=challenge.id, content_ids=[ai[2].id, real[1].id])
    before = _items(challenge)
    Vote.objects.create(user=user, item=before[ai[2].id], decision="reject")  # layers: allow test
    Vote.objects.create(user=user, item=before[real[1].id], decision="accept")  # layers: allow test

    round_open(user=None, challenge_id=challenge.id)
    after = _items(challenge)
    assert set(after) == {c.id for c in [*ai, *real]}
    assert {c: (i.id, i.position) for c, i in after.items() if c in before} == {
        c: (i.id, i.position) for c, i in before.items()
    }
    assert sorted(i.position for c, i in after.items() if c not in before) == [3, 4, 5]  # after the existing ones
    assert Vote.objects.filter(user=user).count() == 2  # layers: allow test
    assert jury_progress_get(user=user, challenge_id=challenge.id) == {"voted": 2, "total": 5, "done": False}

    jury_items_create(user=None, challenge_id=challenge.id, content_ids=list(after))  # idempotent
    assert len(_items(challenge)) == 5


def test_items_are_created_shuffled_over_all_images(staff):
    ai, real = contents_make(staff, ai=6, real=6)
    orders = set()
    for day in range(1, 7):
        challenge = round_to_open(staff, ai[:4], real[:4], day=timezone.localdate().replace(day=day))
        order = tuple(i.content_id for i in jury_item_list(user=None, challenge_id=challenge.id))
        assert sorted(order) == sorted(c.id for c in [*ai[:4], *real[:4]])  # all AI options plus all real contents
        orders.add(order)
    assert len(orders) > 1  # shuffled


def test_players_see_items_of_open_and_revealed_rounds_only(staff, player):
    ai, real = contents_make(staff)
    challenge = challenge_make(staff, ai, real)
    jury_items_create(user=None, challenge_id=challenge.id, content_ids=[ai[0].id, real[0].id])
    assert jury_item_base_list(user=player, challenge_id=challenge.id).count() == 0  # draft
    assert jury_item_base_list(user=staff, challenge_id=challenge.id).count() == 2
    round_open(user=None, challenge_id=challenge.id)
    assert jury_item_base_list(user=player, challenge_id=challenge.id).count() == 5
    round_close(user=None, challenge_id=challenge.id)
    assert jury_item_base_list(user=player, challenge_id=challenge.id).count() == 5


def test_images_put_in_a_challenge_by_an_admin_are_marked_served(staff):
    ai, real = contents_make(staff, ai=3, real=3)
    challenge = challenge_make(staff, ai[:1], real[:1])
    served = lambda: set(Content.objects.filter(served=True).values_list("id", flat=True))  # layers: allow test
    assert served() == {ai[0].id, real[0].id}
    challenge_update(user=staff, challenge_id=challenge.id, data={"ai_option_ids": [ai[1].id, ai[2].id]})
    assert served() == {ai[0].id, ai[1].id, ai[2].id, real[0].id}


def test_player_endpoint_queries_do_not_grow(client, staff, make_user):
    def run(n: int, day: int) -> dict:
        ai, real = contents_make(staff, ai=n, real=n)
        users = [make_user(f"q{n}-{i}@example.com") for i in range(n)]
        challenge = round_played(
            staff, {u: ai[i] for i, u in enumerate(users)}, ai, real, day=timezone.localdate().replace(day=day)
        )
        counts = {}
        for name, url in (
            ("jury", f"/api/challenges/{challenge.id}/jury/"),
            ("options", f"/api/challenges/{challenge.id}/options/"),
            ("my_result", f"/api/challenges/{challenge.id}/my-result/"),
            ("today", "/api/game/today/"),
        ):
            client.force_login(users[0])
            with CaptureQueriesContext(connection) as ctx:
                assert client.get(url).status_code == 200
            counts[name] = len(ctx)
        return counts

    assert run(3, 1) == run(9, 2)


def test_core_seed_is_idempotent_and_survives_the_scheduler(capsys):
    today = timezone.localdate()

    def rounds() -> list[tuple]:
        return [(c.date, c.status) for c in Challenge.objects.order_by("date")]  # layers: allow test

    call_command("core_seed")
    first = rounds()
    assert first[0] == (today, "open") and [s for _, s in first[1:]] == ["draft", "draft"]
    call_command("core_seed")
    assert rounds() == first

    call_command("core_seed", "--reset-round")
    assert rounds() == first

    # a fresh database where the scheduler was faster than the seed: today and tomorrow exist already
    Challenge.objects.all().delete()  # layers: allow test
    Content.objects.update(served=False)  # layers: allow test
    round_advance_due(user=None)
    prepared = rounds()
    assert len(prepared) == 2 and prepared[0] == (today, "open")
    call_command("core_seed")  # must not crash or duplicate
    assert [d for d, _ in rounds()] == [today + timedelta(days=n) for n in range(3)]
    assert "already" in capsys.readouterr().out
