from datetime import timedelta

import pytest
from django.core.exceptions import PermissionDenied
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.challenges.models import Challenge
from apps.challenges.services import challenge_update
from apps.core.exceptions import ApplicationError
from apps.game.services import round_advance_due, round_close, round_open
from apps.game.tests.helpers import (
    challenge_make,
    contents_make,
    play,
    round_played,
    round_to_open,
)
from apps.juries.models import Vote
from apps.juries.selectors import jury_item_list
from apps.scores.models import ScoreEntry
from apps.scores.selectors import score_entry_list, score_stats_list
from apps.scores.services import score_adjust, score_round_award
from apps.users.selectors import user_list

pytestmark = pytest.mark.django_db


@pytest.fixture
def players(make_user):
    return [make_user(f"p{i}@example.com") for i in range(1, 6)]


def points_of(user) -> int:
    return score_stats_list(user=None).get(pk=user.pk).points


def test_full_round_happy_path(staff, players):
    ai, real = contents_make(staff)
    a1, a2, a3 = ai
    r1, r2 = real
    p1, p2, p3, p4, p5 = players
    challenge = round_to_open(staff, ai, real)
    assert challenge.status == Challenge.Status.OPEN
    assert jury_item_list(user=None, challenge_id=challenge.id).count() == 5  # all AI options + all real contents

    # a1 accepted 4-0 (wrong), a2 rejected 0-4, a3 tied 2-2, r1 accepted, r2 rejected (wrong).
    plan = {a1.id: "accept", r1.id: "accept", r2.id: "reject", a2.id: "reject"}
    play(p1, challenge, {**plan, a3.id: "accept"}, a1)
    play(p2, challenge, {**plan, a3.id: "accept"}, a1)
    play(p3, challenge, {**plan, a3.id: "reject"}, a2)
    play(p4, challenge, {**plan, a3.id: "reject"}, a2)
    # p5 never plays

    challenge = round_close(user=staff, challenge_id=challenge.id)
    assert challenge.status == Challenge.Status.REVEALED

    decisions = {i.content_id: (i.decision, i.accept_count, i.reject_count) for i in jury_item_list(user=None, challenge_id=challenge.id)}
    assert decisions[a1.id] == ("accepted", 4, 0)
    assert decisions[a2.id] == ("rejected", 0, 4)
    assert decisions[a3.id] == ("no_majority", 2, 2)
    assert decisions[r1.id] == ("accepted", 4, 0)
    assert decisions[r2.id] == ("rejected", 0, 4)

    # Pickers p1, p2 +1 (a1 accepted). Jurors: reject a2 and accept r1 are correct for all four.
    assert [points_of(p) for p in players] == [3, 3, 2, 2, 0]
    assert not score_entry_list(user=None).filter(item__content=a3).exists()  # no points on no_majority


def test_close_is_idempotent(staff, players):
    ai, real = contents_make(staff)
    p1, p2 = players[:2]
    challenge = round_played(staff, {p1: ai[0], p2: ai[1]}, ai, real, accept={*ai, *real})
    round_close(user=staff, challenge_id=challenge.id)
    count = ScoreEntry.objects.count()
    assert count > 0

    round_close(user=staff, challenge_id=challenge.id)
    score_round_award(user=staff, challenge_id=challenge.id)
    assert ScoreEntry.objects.count() == count


def test_score_entry_unique_constraint_blocks_duplicates(staff, players):
    ai, real = contents_make(staff)
    challenge = round_to_open(staff, ai, real)
    item = jury_item_list(user=None, challenge_id=challenge.id).first()
    ScoreEntry.objects.create(user=players[0], challenge=challenge, role="juror", points=1, item=item)
    with pytest.raises(IntegrityError), transaction.atomic():
        ScoreEntry.objects.create(user=players[0], challenge=challenge, role="juror", points=1, item=item)


def test_zero_votes_means_no_majority(staff, players):
    ai, real = contents_make(staff)
    challenge = round_to_open(staff, ai, real)
    round_close(user=staff, challenge_id=challenge.id)
    decisions = set(jury_item_list(user=None, challenge_id=challenge.id).values_list("decision", flat=True))
    assert decisions == {"no_majority"}
    assert ScoreEntry.objects.count() == 0


def test_tie_gives_no_points(staff, players):
    ai, real = contents_make(staff, ai=2, real=1)
    p1, p2 = players[:2]
    challenge = round_to_open(staff, ai, real)
    # real content: p1 accepts, p2 rejects -> tie
    play(p1, challenge, {ai[0].id: "reject", ai[1].id: "reject", real[0].id: "accept"}, ai[0])
    play(p2, challenge, {ai[0].id: "reject", ai[1].id: "reject", real[0].id: "reject"}, ai[1])
    round_close(user=staff, challenge_id=challenge.id)
    tied = jury_item_list(user=None, challenge_id=challenge.id).get(content=real[0])
    assert tied.decision == "no_majority"
    assert not score_entry_list(user=None).filter(item=tied).exists()


def test_open_requires_options(staff):
    ai, real = contents_make(staff, ai=1, real=1)
    challenge = challenge_make(staff, ai, real)
    with pytest.raises(ApplicationError):
        round_open(user=staff, challenge_id=challenge.id)


def test_lifecycle_order_enforced(staff):
    ai, real = contents_make(staff)
    challenge = challenge_make(staff, ai, real)
    with pytest.raises(ApplicationError):
        round_close(user=staff, challenge_id=challenge.id)
    round_open(user=staff, challenge_id=challenge.id)
    with pytest.raises(ApplicationError):
        round_open(user=staff, challenge_id=challenge.id)


def test_lifecycle_requires_staff(player, staff):
    ai, real = contents_make(staff)
    challenge = challenge_make(staff, ai, real)
    with pytest.raises(PermissionDenied):
        round_open(user=player, challenge_id=challenge.id)


def test_edit_only_while_draft(staff):
    ai, real = contents_make(staff)
    challenge = round_to_open(staff, ai, real)
    with pytest.raises(ApplicationError):
        challenge_update(user=staff, challenge_id=challenge.id, data={"title": "Novo"})


def test_challenge_validation(staff):
    ai, real = contents_make(staff)
    challenge = challenge_make(staff, ai, real)
    with pytest.raises(ApplicationError):  # real content as an AI option
        challenge_update(user=staff, challenge_id=challenge.id, data={"ai_option_ids": [real[0].id]})
    with pytest.raises(ApplicationError):  # end before start
        challenge_update(user=staff, challenge_id=challenge.id, data={"opens_at": challenge.closes_at + timedelta(hours=1)})
    with pytest.raises(Exception):  # date unique
        challenge_make(staff, ai, real)


def test_adjust_points_needs_reason_and_records_creator(staff, player):
    ai, real = contents_make(staff)
    challenge = challenge_make(staff, ai, real)
    with pytest.raises(ApplicationError):
        score_adjust(user=staff, user_id=player.id, challenge_id=challenge.id, points=2, reason="  ")
    entry = score_adjust(user=staff, user_id=player.id, challenge_id=challenge.id, points=2, reason="Bonus")
    assert entry.created_by == staff
    assert points_of(player) == 2
    with pytest.raises(PermissionDenied):
        score_adjust(user=player, user_id=player.id, challenge_id=challenge.id, points=5, reason="x")


def test_game_advance_moves_by_time(staff, players, capsys):
    ai, real = contents_make(staff)
    challenge = challenge_make(staff, ai, real)
    Challenge.objects.filter(pk=challenge.pk).update(opens_at=timezone.now() + timedelta(hours=1))

    call_command("game_advance")
    challenge.refresh_from_db()
    assert challenge.status == "draft"  # not due yet

    Challenge.objects.filter(pk=challenge.pk).update(opens_at=timezone.now() - timedelta(minutes=1))
    call_command("game_advance")
    challenge.refresh_from_db()
    assert challenge.status == "open"
    assert "izrada -> otvoreno" in capsys.readouterr().out

    call_command("game_advance")
    challenge.refresh_from_db()
    assert challenge.status == "open"  # still before closes_at

    Challenge.objects.filter(pk=challenge.pk).update(closes_at=timezone.now() - timedelta(seconds=1))
    call_command("game_advance")
    challenge.refresh_from_db()
    assert challenge.status == "revealed"


def test_game_advance_catches_up_in_one_run(staff, players):
    ai, real = contents_make(staff)
    challenge = challenge_make(staff, ai, real)
    past = timezone.now() - timedelta(hours=3)
    Challenge.objects.filter(pk=challenge.pk).update(opens_at=past - timedelta(hours=1), closes_at=past)
    assert len(round_advance_due(user=None)) == 2
    challenge.refresh_from_db()
    assert challenge.status == "revealed"


def test_vote_constraint_confidence(staff, players):
    ai, real = contents_make(staff)
    challenge = round_to_open(staff, ai, real)
    item = jury_item_list(user=None, challenge_id=challenge.id).first()
    with pytest.raises(IntegrityError), transaction.atomic():
        Vote.objects.create(user=players[0], item=item, decision="accept", confidence=4)


def test_user_list_unchanged_by_round(staff, players):
    assert user_list(user=staff).count() == 6
