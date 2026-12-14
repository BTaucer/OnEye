from datetime import timedelta

import pytest
from django.core.exceptions import PermissionDenied
from django.utils import timezone

from apps.challenges.models import Challenge
from apps.challenges.services import submission_create
from apps.core.exceptions import ApplicationError
from apps.game.services import round_close, round_start_voting
from apps.game.tests.helpers import contents_make, round_to_selection, round_to_voting
from apps.juries.models import Vote
from apps.juries.selectors import jury_item_list, jury_item_list_for_juror
from apps.juries.services import vote_create

pytestmark = pytest.mark.django_db


@pytest.fixture
def selection(staff):
    ai, real = contents_make(staff)
    return round_to_selection(staff, ai, real), ai, real


def test_submit_rules(selection, make_user, staff):
    challenge, ai, real = selection
    user = make_user("a@example.com")
    submission = submission_create(user=user, challenge_id=challenge.id, content_id=ai[0].id)
    assert submission.content == ai[0]

    with pytest.raises(ApplicationError, match="Već ste"):
        submission_create(user=user, challenge_id=challenge.id, content_id=ai[1].id)

    other = make_user("b@example.com")
    with pytest.raises(ApplicationError):  # a real image is not an option
        submission_create(user=other, challenge_id=challenge.id, content_id=real[0].id)

    outsider_ai, _ = contents_make(staff, ai=1, real=0)
    with pytest.raises(ApplicationError):  # AI image not in this challenge
        submission_create(user=other, challenge_id=challenge.id, content_id=outsider_ai[0].id)


def test_submit_requires_consent_and_active(selection, make_user):
    challenge, ai, _ = selection
    with pytest.raises(PermissionDenied):
        submission_create(user=make_user("n@example.com", consented=False), challenge_id=challenge.id, content_id=ai[0].id)
    banned = make_user("b@example.com")
    banned.is_active = False
    with pytest.raises(PermissionDenied):
        submission_create(user=banned, challenge_id=challenge.id, content_id=ai[0].id)


def test_submit_outside_selection(selection, make_user, staff):
    challenge, ai, _ = selection
    user = make_user("a@example.com")
    round_start_voting(user=staff, challenge_id=challenge.id)
    with pytest.raises(ApplicationError):
        submission_create(user=user, challenge_id=challenge.id, content_id=ai[0].id)


def test_submit_after_deadline(selection, make_user):
    challenge, ai, _ = selection
    Challenge.objects.filter(pk=challenge.pk).update(selection_ends_at=timezone.now() - timedelta(seconds=1))
    with pytest.raises(ApplicationError):
        submission_create(user=make_user("a@example.com"), challenge_id=challenge.id, content_id=ai[0].id)


def test_draft_is_invisible_to_players(staff, make_user):
    from django.http import Http404

    from apps.game.tests.helpers import challenge_make

    ai, real = contents_make(staff)
    challenge = challenge_make(staff, ai, real)
    with pytest.raises(Http404):
        submission_create(user=make_user("a@example.com"), challenge_id=challenge.id, content_id=ai[0].id)


@pytest.fixture
def voting(staff, make_user):
    ai, real = contents_make(staff)
    p1, p2, outsider = make_user("p1@example.com"), make_user("p2@example.com"), make_user("o@example.com")
    challenge = round_to_voting(staff, {p1: ai[0], p2: ai[1]}, ai, real)
    return challenge, p1, p2, outsider, ai, real


def item_of(challenge, content):
    return jury_item_list(user=None, challenge_id=challenge.id).get(content=content)


def test_vote_by_non_juror(voting):
    challenge, p1, p2, outsider, ai, real = voting
    item = item_of(challenge, real[0])
    with pytest.raises(PermissionDenied):
        vote_create(user=outsider, challenge_id=challenge.id, item_id=item.id, decision="accept")
    with pytest.raises(PermissionDenied):
        jury_item_list_for_juror(user=outsider, challenge_id=challenge.id)


def test_vote_on_own_pick(voting):
    challenge, p1, p2, outsider, ai, real = voting
    with pytest.raises(ApplicationError, match="sami odabrali"):
        vote_create(user=p1, challenge_id=challenge.id, item_id=item_of(challenge, ai[0]).id, decision="accept")
    assert item_of(challenge, ai[0]).id not in [i.id for i in jury_item_list_for_juror(user=p1, challenge_id=challenge.id)]


def test_double_vote(voting):
    challenge, p1, *_ , real = voting
    item = item_of(challenge, real[0])
    vote_create(user=p1, challenge_id=challenge.id, item_id=item.id, decision="accept", confidence=2)
    with pytest.raises(ApplicationError, match="Već ste glasali"):
        vote_create(user=p1, challenge_id=challenge.id, item_id=item.id, decision="reject")
    assert Vote.objects.filter(user=p1, item=item).count() == 1


def test_vote_outside_voting(staff, make_user):
    ai, real = contents_make(staff)
    p1 = make_user("p1@example.com")
    challenge = round_to_selection(staff, ai, real)
    submission_create(user=p1, challenge_id=challenge.id, content_id=ai[0].id)
    with pytest.raises(ApplicationError):
        vote_create(user=p1, challenge_id=challenge.id, item_id=1, decision="accept")

    challenge = round_start_voting(user=staff, challenge_id=challenge.id)
    item = item_of(challenge, real[0])
    round_close(user=staff, challenge_id=challenge.id)
    with pytest.raises(ApplicationError):
        vote_create(user=p1, challenge_id=challenge.id, item_id=item.id, decision="accept")


def test_vote_item_from_other_challenge(voting, staff):
    from datetime import date

    challenge, p1, *_, real = voting
    ai2, real2 = contents_make(staff)
    other = round_to_voting(staff, {p1: ai2[0]}, ai2, real2, day=date(2026, 12, 15))
    with pytest.raises(ApplicationError, match="ne pripada"):
        vote_create(user=p1, challenge_id=other.id, item_id=item_of(challenge, real[0]).id, decision="accept")


def test_vote_decision_is_validated(voting):
    challenge, p1, *_, real = voting
    with pytest.raises(Exception):
        vote_create(
            user=p1, challenge_id=challenge.id, item_id=item_of(challenge, real[0]).id, decision="maybe"
        )
