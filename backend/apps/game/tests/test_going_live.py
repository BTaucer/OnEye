"""Going live (PLAN section 12): remove all images, delete untouched drafts, top up drafts that lost images."""

from datetime import date

import pytest
from django.core.exceptions import PermissionDenied

from apps.challenges.models import Challenge
from apps.challenges.selectors import challenge_list
from apps.challenges.services import challenge_create
from apps.contents.models import Content
from apps.contents.selectors import content_list
from apps.contents.services import content_remove
from apps.game.services import content_pool_clear, round_advance_due, round_close, round_draft_top_up
from apps.game.tests.helpers import contents_make, round_played, round_to_open
from apps.juries.selectors import jury_item_list_for_player
from apps.juries.services import vote_create
from apps.scores.selectors import score_entry_list

pytestmark = pytest.mark.django_db

URL = "/api/backoffice/contents/remove-all/"


def _future_draft(staff, ai, real, *, day: date = date(2026, 12, 20)) -> Challenge:
    """A draft that is not due yet."""
    return challenge_create(
        user=staff,
        data={
            "date": day,
            "title": f"Dan {day}",
            "ai_option_ids": [c.id for c in ai],
            "real_content_ids": [c.id for c in real],
        },
    )


def _ids(challenge) -> tuple[set[int], set[int]]:
    return (
        set(challenge.ai_options.values_list("id", flat=True)),
        set(challenge.real_contents.values_list("id", flat=True)),
    )


# --- remove all -------------------------------------------------------------------------------------------------------


def test_remove_all_via_api(client, staff, player):
    ai, real = contents_make(staff, ai=5, real=4)
    content_remove(user=staff, content_id=ai[0].id)  # already removed: not counted
    _future_draft(staff, ai[1:], real)
    client.force_login(player)
    assert client.post(URL).status_code == 403
    client.force_login(staff)
    response = client.post(URL)
    assert response.status_code == 200 and response.json() == {"removed": 8, "drafts_deleted": 1}
    assert content_list(user=None).count() == 0
    assert Challenge.objects.count() == 0  # layers: allow test
    assert client.post(URL).json() == {"removed": 0, "drafts_deleted": 0}


def test_remove_all_needs_staff(player):
    with pytest.raises(PermissionDenied):
        content_pool_clear(user=player)


def test_open_and_revealed_rounds_are_not_changed(staff, make_user):
    ai, real = contents_make(staff, ai=4, real=4)
    first, second = make_user("a@example.com"), make_user("b@example.com")
    revealed = round_played(staff, {first: ai[0]}, ai, real, day=date(2026, 12, 10))
    round_close(user=staff, challenge_id=revealed.id)
    round_played(staff, {second: ai[1]}, ai, real, day=date(2026, 12, 15))
    entries = score_entry_list(user=None).count()
    snapshot = {c.id: (c.status, _ids(c), c.opens_at, c.closes_at) for c in Challenge.objects.all()}  # layers: allow test

    assert content_pool_clear(user=staff) == {"removed": 8, "drafts_deleted": 0}
    assert {c.id: (c.status, _ids(c), c.opens_at, c.closes_at) for c in Challenge.objects.all()} == snapshot  # layers: allow test
    assert score_entry_list(user=None).count() == entries
    assert {c.status for c in Challenge.objects.all()} == {"revealed", "open"}  # layers: allow test


def test_draft_with_votes_submissions_or_ledger_is_never_deleted(staff, make_user):
    from apps.challenges.models import Submission
    from apps.scores.services import score_adjust

    ai, real = contents_make(staff, ai=4, real=4)
    voter, picker, adjusted = (make_user(f"{n}@example.com") for n in "abc")

    with_votes = round_to_open(staff, ai, real, day=date(2026, 12, 11))
    item = jury_item_list_for_player(user=voter, challenge_id=with_votes.id)[0]
    vote_create(user=voter, challenge_id=with_votes.id, item_id=item.id, decision="accept")
    Challenge.objects.filter(pk=with_votes.pk).update(status="draft")  # layers: allow test

    with_pick = _future_draft(staff, ai, real, day=date(2026, 12, 21))
    Submission.objects.create(user=picker, challenge=with_pick, content=ai[0])  # layers: allow test

    with_ledger = _future_draft(staff, ai, real, day=date(2026, 12, 22))
    score_adjust(user=staff, user_id=adjusted.id, challenge_id=with_ledger.id, points=2, reason="Test")

    untouched = _future_draft(staff, ai, real, day=date(2026, 12, 23))

    assert content_pool_clear(user=staff) == {"removed": 8, "drafts_deleted": 1}
    left = set(challenge_list(user=None).values_list("id", flat=True))
    assert left == {with_votes.id, with_pick.id, with_ledger.id} and untouched.id not in left
    assert Challenge.objects.get(pk=with_votes.pk).status == "draft"  # layers: allow test


# --- top-up of drafts -------------------------------------------------------------------------------------------------


def test_top_up_replaces_only_removed_images(staff):
    ai, real = contents_make(staff, ai=10, real=10)
    draft = _future_draft(staff, ai[:4], real[:4])
    content_remove(user=staff, content_id=ai[0].id)
    content_remove(user=staff, content_id=real[1].id)
    content_remove(user=staff, content_id=real[2].id)
    assert round_advance_due(user=None)  # runs at some hour of 2026-12-15; the draft is not due
    ai_ids, real_ids = _ids(draft)
    assert len(ai_ids) == 4 and len(real_ids) == 4
    assert {ai[1].id, ai[2].id, ai[3].id} <= ai_ids and ai[0].id not in ai_ids
    assert {real[0].id, real[3].id} <= real_ids and not {real[1].id, real[2].id} & real_ids
    assert ai_ids - {c.id for c in ai[:4]} <= {c.id for c in ai[4:]}
    assert not Content.objects.filter(id__in=ai_ids | real_ids, is_removed=True).exists()  # layers: allow test
    assert Content.objects.filter(id__in=ai_ids | real_ids, served=False).count() == 0  # layers: allow test
    assert draft.status == "draft"
    before = (ai_ids, real_ids)
    round_advance_due(user=None)  # nothing left to replace: stable
    assert _ids(draft) == before


def test_top_up_never_repeats_an_image_of_the_day(staff):
    ai, real = contents_make(staff, ai=5, real=4)  # one spare AI image
    draft = _future_draft(staff, ai[:4], real)
    content_remove(user=staff, content_id=ai[0].id)
    round_draft_top_up(user=None, challenge_id=draft.id)
    assert _ids(draft)[0] == {ai[1].id, ai[2].id, ai[3].id, ai[4].id}


def test_top_up_keeps_the_draft_when_the_pool_cannot_fill_the_gap(staff):
    ai, real = contents_make(staff, ai=4, real=4)
    draft = _future_draft(staff, ai, real)
    content_remove(user=staff, content_id=ai[0].id)  # 3 AI images are left in the whole pool
    assert round_draft_top_up(user=None, challenge_id=draft.id) is None
    assert _ids(draft) == ({c.id for c in ai}, {c.id for c in real})  # present behaviour: untouched


def test_top_up_ignores_drafts_built_with_fewer_images_on_purpose(staff):
    ai, real = contents_make(staff, ai=10, real=10)
    small = _future_draft(staff, ai[:2], real[:1])
    big = _future_draft(staff, ai[2:8], real[1:7], day=date(2026, 12, 21))  # 6 + 6 images
    content_remove(user=staff, content_id=ai[2].id)  # big keeps 5 AI images: no gap
    round_advance_due(user=None)
    assert _ids(small) == ({ai[0].id, ai[1].id}, {real[0].id})
    assert ai[2].id not in _ids(big)[0] and len(_ids(big)[0]) == 5 and len(_ids(big)[1]) == 6


def test_top_up_of_a_small_draft_that_lost_an_image_replaces_only_that_image(staff):
    ai, real = contents_make(staff, ai=10, real=10)
    small = _future_draft(staff, ai[:2], real[:1])
    content_remove(user=staff, content_id=ai[0].id)
    round_advance_due(user=None)
    ai_ids, real_ids = _ids(small)
    assert len(ai_ids) == 2 and ai[1].id in ai_ids and ai[0].id not in ai_ids
    assert real_ids == {real[0].id}


def test_after_going_live_new_days_need_four_and_four_new_images(staff):
    ai, real = contents_make(staff, ai=4, real=4)
    content_pool_clear(user=staff)
    assert round_advance_due(user=None) == []
    contents_make(staff, ai=4, real=3)
    assert round_advance_due(user=None) == []
    contents_make(staff, ai=0, real=1)
    assert any("pripremljen" in line for line in round_advance_due(user=None))


# --- parallel runs (found on Postgres: deadlocks between "remove all" and the scheduler) ------------------------------


def test_round_open_locks_the_pool_before_the_challenge(staff, monkeypatch):
    """Lock order is the pool, then challenge rows, in every service. The other order deadlocked on Postgres."""
    from apps.game import services

    ai, real = contents_make(staff, ai=4, real=4)
    draft = _future_draft(staff, ai, real)
    calls = []
    pool_lock, challenge_get = services.content_pool_lock, services.challenge_get
    monkeypatch.setattr(services, "content_pool_lock", lambda **kw: (calls.append("pool"), pool_lock(**kw))[1])
    monkeypatch.setattr(services, "challenge_get", lambda **kw: (calls.append("challenge"), challenge_get(**kw))[1])
    services.round_open(user=staff, challenge_id=draft.id)
    assert calls[:2] == ["pool", "challenge"]


def test_scheduler_ignores_a_draft_that_remove_all_deleted_meanwhile(staff, monkeypatch):
    """The scheduler lists due drafts without locking; "remove all" may delete one before it is opened or topped up."""
    from apps.game import services

    ai, real = contents_make(staff, ai=8, real=8)
    gone = _future_draft(staff, ai[:4], real[:4])
    stale_due = [gone]
    stale_gap = [type("Gap", (), {"id": gone.id})()]
    content_pool_clear(user=staff)  # deletes the draft
    monkeypatch.setattr(services, "challenge_due_list", lambda **kw: stale_due)
    monkeypatch.setattr(services, "challenge_draft_gap_list", lambda **kw: stale_gap)
    gone.status = "draft"
    assert round_advance_due(user=None) == []  # no crash, nothing reported
