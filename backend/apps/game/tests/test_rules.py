from datetime import date, timedelta

import pytest
from django.core.exceptions import PermissionDenied
from django.utils import timezone

from apps.challenges.models import Challenge
from apps.challenges.services import submission_create
from apps.core.exceptions import ApplicationError
from apps.game.services import pick_submit, round_close
from apps.game.tests.helpers import challenge_make, contents_make, play, round_to_open, votes_cast
from apps.juries.models import Vote
from apps.juries.selectors import jury_item_list, jury_item_list_for_player
from apps.juries.services import vote_create

pytestmark = pytest.mark.django_db


@pytest.fixture
def opened(staff):
    ai, real = contents_make(staff)
    return round_to_open(staff, ai, real), ai, real


def item_of(challenge, content):
    return jury_item_list(user=None, challenge_id=challenge.id).get(content=content)


def judged(user, challenge, ai, real) -> None:
    votes_cast(user, challenge, {c.id: "accept" for c in [*ai, *real]})


def test_submit_rules(opened, make_user, staff):
    challenge, ai, real = opened
    user = make_user("a@example.com")
    judged(user, challenge, ai, real)
    submission = pick_submit(user=user, challenge_id=challenge.id, content_id=ai[0].id)
    assert submission.content == ai[0]

    with pytest.raises(ApplicationError, match="Već ste"):
        pick_submit(user=user, challenge_id=challenge.id, content_id=ai[1].id)

    other = make_user("b@example.com")
    judged(other, challenge, ai, real)
    with pytest.raises(ApplicationError):  # a real image is not an option
        pick_submit(user=other, challenge_id=challenge.id, content_id=real[0].id)

    outsider_ai, _ = contents_make(staff, ai=1, real=0)
    with pytest.raises(ApplicationError):  # AI image not in this challenge
        pick_submit(user=other, challenge_id=challenge.id, content_id=outsider_ai[0].id)


def test_submit_requires_consent_and_active(opened, make_user):
    challenge, ai, _ = opened
    with pytest.raises(PermissionDenied):
        pick_submit(user=make_user("n@example.com", consented=False), challenge_id=challenge.id, content_id=ai[0].id)
    banned = make_user("b@example.com")
    banned.is_active = False
    with pytest.raises(PermissionDenied):
        pick_submit(user=banned, challenge_id=challenge.id, content_id=ai[0].id)


def test_submit_outside_open_round(opened, make_user, staff):
    challenge, ai, real = opened
    user = make_user("a@example.com")
    judged(user, challenge, ai, real)
    round_close(user=staff, challenge_id=challenge.id)
    with pytest.raises(ApplicationError):
        pick_submit(user=user, challenge_id=challenge.id, content_id=ai[0].id)


def test_submit_after_deadline(opened, make_user):
    challenge, ai, real = opened
    user = make_user("a@example.com")
    judged(user, challenge, ai, real)
    Challenge.objects.filter(pk=challenge.pk).update(closes_at=timezone.now() - timedelta(seconds=1))
    with pytest.raises(ApplicationError):
        pick_submit(user=user, challenge_id=challenge.id, content_id=ai[0].id)


def test_draft_is_invisible_to_players(staff, make_user):
    from django.http import Http404

    ai, real = contents_make(staff)
    challenge = challenge_make(staff, ai, real)
    with pytest.raises(Http404):
        submission_create(user=make_user("a@example.com"), challenge_id=challenge.id, content_id=ai[0].id)
    with pytest.raises(Http404):
        pick_submit(user=make_user("b@example.com"), challenge_id=challenge.id, content_id=ai[0].id)


def test_every_player_can_vote_on_everything_including_own_pick(opened, make_user):
    challenge, ai, real = opened
    p1 = make_user("p1@example.com")
    play(p1, challenge, {c.id: "accept" for c in [*ai, *real]}, ai[0])
    assert Vote.objects.filter(user=p1, item=item_of(challenge, ai[0])).exists()  # layers: allow test
    assert Vote.objects.filter(user=p1).count() == 5  # layers: allow test


def test_double_vote(opened, make_user):
    challenge, ai, real = opened
    p1 = make_user("p1@example.com")
    item = item_of(challenge, real[0])
    vote_create(user=p1, challenge_id=challenge.id, item_id=item.id, decision="accept", confidence=2)
    with pytest.raises(ApplicationError, match="Već ste glasali"):
        vote_create(user=p1, challenge_id=challenge.id, item_id=item.id, decision="reject")
    assert Vote.objects.filter(user=p1, item=item).count() == 1


def test_vote_outside_open_round(opened, staff, make_user):
    challenge, ai, real = opened
    p1 = make_user("p1@example.com")
    item = item_of(challenge, real[0])
    Challenge.objects.filter(pk=challenge.pk).update(closes_at=timezone.now() - timedelta(seconds=1))
    with pytest.raises(ApplicationError):
        vote_create(user=p1, challenge_id=challenge.id, item_id=item.id, decision="accept")
    Challenge.objects.filter(pk=challenge.pk).update(closes_at=timezone.now() + timedelta(hours=1))
    round_close(user=staff, challenge_id=challenge.id)
    with pytest.raises(ApplicationError):
        vote_create(user=p1, challenge_id=challenge.id, item_id=item.id, decision="accept")
    with pytest.raises(ApplicationError):
        jury_item_list_for_player(user=p1, challenge_id=challenge.id)


def test_vote_item_from_other_challenge(opened, staff, make_user):
    challenge, ai, real = opened
    p1 = make_user("p1@example.com")
    ai2, real2 = contents_make(staff)
    other = round_to_open(staff, ai2, real2, day=date(2026, 12, 15))
    with pytest.raises(ApplicationError, match="ne pripada"):
        vote_create(user=p1, challenge_id=other.id, item_id=item_of(challenge, real[0]).id, decision="accept")


def test_vote_decision_is_validated(opened, make_user):
    challenge, ai, real = opened
    with pytest.raises(Exception):
        vote_create(
            user=make_user("p1@example.com"),
            challenge_id=challenge.id,
            item_id=item_of(challenge, real[0]).id,
            decision="maybe",
        )
