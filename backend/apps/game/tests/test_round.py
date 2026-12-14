from datetime import timedelta

import pytest
from django.core.exceptions import PermissionDenied
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.challenges.models import Challenge
from apps.challenges.services import challenge_update, submission_create
from apps.core.exceptions import ApplicationError
from apps.game.services import round_advance_due, round_close, round_open, round_start_voting
from apps.game.tests.helpers import (
    challenge_make,
    contents_make,
    round_to_selection,
    round_to_voting,
    votes_cast,
)
from apps.juries.models import JuryItem, JuryMember, Vote
from apps.juries.selectors import jury_item_list, jury_member_list
from apps.juries.services import vote_create
from apps.scores.models import ScoreEntry
from apps.scores.selectors import score_entry_list, score_leaderboard_list, score_stats_list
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
    challenge = round_to_voting(staff, {p1: a1, p2: a1, p3: a2, p4: a2, p5: a3}, ai, real)

    assert challenge.status == Challenge.Status.VOTING
    assert jury_item_list(user=None, challenge_id=challenge.id).count() == 5
    assert JuryMember.objects.filter(challenge=challenge).count() == 5

    # a1 accepted 3-0, a2 rejected 0-3, a3 tied 2-2, r1 accepted, r2 rejected (wrong).
    plan = {a1.id: "accept", r1.id: "accept", r2.id: "reject", a2.id: "reject"}
    for user in (p1, p2, p5):
        votes_cast(user, challenge, {**plan, a3.id: "accept"})
    votes_cast(p3, challenge, {**plan, a3.id: "reject"})
    votes_cast(p4, challenge, {**plan, a3.id: "reject"})
    # a3 votes: p1 accept, p2 accept, p3 reject, p4 reject (p5 owns it) -> 2-2

    challenge = round_close(user=staff, challenge_id=challenge.id)
    assert challenge.status == Challenge.Status.REVEALED

    decisions = {i.content_id: (i.decision, i.accept_count, i.reject_count) for i in jury_item_list(user=None, challenge_id=challenge.id)}
    assert decisions[a1.id] == ("accepted", 3, 0)
    assert decisions[a2.id] == ("rejected", 0, 3)
    assert decisions[a3.id] == ("no_majority", 2, 2)
    assert decisions[r1.id] == ("accepted", 5, 0)
    assert decisions[r2.id] == ("rejected", 0, 5)

    # Players: p1, p2 +1 (a1 accepted). Jurors: reject a2 correct (p1, p2, p5), accept r1 correct (all).
    assert [points_of(p) for p in players] == [3, 3, 1, 1, 2]
    assert not score_entry_list(user=None).filter(item__content=a3).exists()  # no points on no_majority


def test_close_is_idempotent(staff, players):
    ai, real = contents_make(staff)
    p1, p2 = players[:2]
    challenge = round_to_voting(staff, {p1: ai[0], p2: ai[1]}, ai, real)
    votes_cast(p1, challenge, {c.id: "accept" for c in ai + real})
    round_close(user=staff, challenge_id=challenge.id)
    count = ScoreEntry.objects.count()
    assert count > 0

    round_close(user=staff, challenge_id=challenge.id)
    score_round_award(user=staff, challenge_id=challenge.id)
    assert ScoreEntry.objects.count() == count


def test_score_entry_unique_constraint_blocks_duplicates(staff, players):
    ai, real = contents_make(staff)
    challenge = round_to_voting(staff, {players[0]: ai[0]}, ai, real)
    item = jury_item_list(user=None, challenge_id=challenge.id).first()
    ScoreEntry.objects.create(user=players[0], challenge=challenge, role="juror", points=1, item=item)
    with pytest.raises(IntegrityError), transaction.atomic():
        ScoreEntry.objects.create(user=players[0], challenge=challenge, role="juror", points=1, item=item)


def test_zero_votes_means_no_majority(staff, players):
    ai, real = contents_make(staff)
    challenge = round_to_voting(staff, {players[0]: ai[0]}, ai, real)
    round_close(user=staff, challenge_id=challenge.id)
    decisions = set(jury_item_list(user=None, challenge_id=challenge.id).values_list("decision", flat=True))
    assert decisions == {"no_majority"}
    assert ScoreEntry.objects.count() == 0


def test_tie_gives_no_points(staff, players):
    ai, real = contents_make(staff, ai=2, real=1)
    p1, p2, p3 = players[:3]
    challenge = round_to_voting(staff, {p1: ai[0], p2: ai[1], p3: ai[1]}, ai, real)
    # real content: p1 accepts, p2 rejects -> tie
    votes_cast(p1, challenge, {ai[1].id: "reject", real[0].id: "accept"})
    votes_cast(p2, challenge, {ai[0].id: "reject", real[0].id: "reject"})
    round_close(user=staff, challenge_id=challenge.id)
    tied = jury_item_list(user=None, challenge_id=challenge.id).get(content=real[0])
    assert tied.decision == "no_majority"
    assert not score_entry_list(user=None).filter(item=tied).exists()


def test_jury_excludes_inactive_and_unconsented(staff, make_user):
    ai, real = contents_make(staff)
    good = make_user("good@example.com")
    banned = make_user("banned@example.com")
    unconsented = make_user("nc@example.com", consented=False)
    for user in (good, banned, unconsented):
        user.last_seen_at = timezone.now()
        user.save(update_fields=["last_seen_at"])
    banned.is_active = False
    banned.save(update_fields=["is_active"])
    challenge = round_to_voting(staff, {good: ai[0]}, ai, real)
    jurors = set(jury_member_list(user=None, challenge_id=challenge.id).values_list("user_id", flat=True))
    assert jurors == {good.id}


def test_jury_candidates_need_recent_activity_or_submission(staff, make_user):
    ai, real = contents_make(staff)
    recent = make_user("recent@example.com")
    stale = make_user("stale@example.com")
    never = make_user("never@example.com")
    recent.last_seen_at = timezone.now() - timedelta(days=1)
    stale.last_seen_at = timezone.now() - timedelta(days=10)
    for user in (recent, stale):
        user.save(update_fields=["last_seen_at"])
    challenge = round_to_voting(staff, {}, ai, real)
    jurors = set(jury_member_list(user=None, challenge_id=challenge.id).values_list("user_id", flat=True))
    assert jurors == {recent.id}
    assert never.id not in jurors


def test_jury_size_limits_jurors(staff, players):
    ai, real = contents_make(staff)
    challenge = round_to_voting(staff, {p: ai[0] for p in players}, ai, real, jury_size=2)
    assert jury_member_list(user=None, challenge_id=challenge.id).count() == 2


def test_open_requires_options(staff):
    ai, real = contents_make(staff, ai=1, real=1)
    challenge = challenge_make(staff, ai, real)
    with pytest.raises(ApplicationError):
        round_open(user=staff, challenge_id=challenge.id)


def test_lifecycle_order_enforced(staff):
    ai, real = contents_make(staff)
    challenge = challenge_make(staff, ai, real)
    with pytest.raises(ApplicationError):
        round_start_voting(user=staff, challenge_id=challenge.id)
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
    challenge = round_to_selection(staff, ai, real)
    with pytest.raises(ApplicationError):
        challenge_update(user=staff, challenge_id=challenge.id, data={"title": "Novo"})


def test_challenge_validation(staff):
    ai, real = contents_make(staff)
    challenge = challenge_make(staff, ai, real)
    with pytest.raises(ApplicationError):  # real content as an AI option
        challenge_update(user=staff, challenge_id=challenge.id, data={"ai_option_ids": [real[0].id]})
    with pytest.raises(ApplicationError):  # end before start
        challenge_update(
            user=staff,
            challenge_id=challenge.id,
            data={"selection_ends_at": challenge.voting_ends_at + timedelta(hours=1)},
        )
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
    challenge = round_to_selection(staff, ai, real)
    submission_create(user=players[0], challenge_id=challenge.id, content_id=ai[0].id)

    call_command("game_advance")
    challenge.refresh_from_db()
    assert challenge.status == "selection"  # not due yet

    Challenge.objects.filter(pk=challenge.pk).update(selection_ends_at=timezone.now() - timedelta(minutes=1))
    call_command("game_advance")
    challenge.refresh_from_db()
    assert challenge.status == "voting"
    assert "odabir -> glasanje" in capsys.readouterr().out

    Challenge.objects.filter(pk=challenge.pk).update(voting_ends_at=timezone.now() - timedelta(seconds=1))
    call_command("game_advance")
    challenge.refresh_from_db()
    assert challenge.status == "revealed"


def test_game_advance_catches_up_in_one_run(staff, players):
    ai, real = contents_make(staff)
    challenge = round_to_selection(staff, ai, real)
    past = timezone.now() - timedelta(hours=3)
    Challenge.objects.filter(pk=challenge.pk).update(
        selection_starts_at=past - timedelta(hours=1), selection_ends_at=past, voting_ends_at=past + timedelta(hours=1)
    )
    assert len(round_advance_due(user=None)) == 2
    challenge.refresh_from_db()
    assert challenge.status == "revealed"


def test_vote_constraint_confidence(staff, players):
    ai, real = contents_make(staff)
    challenge = round_to_voting(staff, {players[0]: ai[0]}, ai, real)
    item = jury_item_list(user=None, challenge_id=challenge.id).first()
    with pytest.raises(IntegrityError), transaction.atomic():
        Vote.objects.create(user=players[0], item=item, decision="accept", confidence=4)


def test_user_list_unchanged_by_round(staff, players):
    assert user_list(user=staff).count() == 6
