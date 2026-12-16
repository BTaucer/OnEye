from datetime import date, datetime, timedelta, timezone as dt_timezone

import pytest
from django.core.exceptions import PermissionDenied
from django.utils import timezone

from apps.challenges.models import Challenge
from apps.contents.models import Content
from apps.contents.selectors import content_pool_stats
from apps.contents.services import content_create, content_remove
from apps.contents.tests.helpers import image_upload
from apps.game.services import round_advance_due, round_prepare_day
from apps.game.tests.helpers import challenge_make, contents_make

pytestmark = pytest.mark.django_db


@pytest.fixture
def clock(monkeypatch):
    """Set the time (Europe/Zagreb) that the whole app sees."""

    def set_to(day: int, hour: int, minute: int = 0, *, month: int = 1) -> None:
        now = timezone.make_aware(datetime(2027, month, day, hour, minute))
        monkeypatch.setattr(timezone, "now", lambda: now)

    set_to(10, 9)
    return set_to


def _ids(challenge) -> tuple[set[int], set[int]]:
    return (
        set(challenge.ai_options.values_list("id", flat=True)),
        set(challenge.real_contents.values_list("id", flat=True)),
    )


def _served(origin: str) -> set[int]:
    return set(Content.objects.filter(origin=origin, served=True).values_list("id", flat=True))  # layers: allow test


def _day(n: int, *, month: int = 1) -> date:
    return date(2027, month, n)


def test_days_are_filled_from_the_cycle_for_the_whole_day(staff, clock):
    ai, real = contents_make(staff, ai=9, real=9)
    round_advance_due(user=None)
    today, tomorrow = Challenge.objects.order_by("date")  # layers: allow test
    assert (today.date.day, today.status) == (10, "open")  # opened at once, whatever the hour
    assert (tomorrow.date.day, tomorrow.status) == (11, "draft")
    assert timezone.localtime(tomorrow.opens_at) == timezone.make_aware(datetime(2027, 1, 11))
    assert timezone.localtime(tomorrow.closes_at) == timezone.make_aware(datetime(2027, 1, 12))
    (ai_1, real_1), (ai_2, real_2) = _ids(today), _ids(tomorrow)
    assert len(ai_1) == len(real_1) == len(ai_2) == len(real_2) == 4
    assert not ai_1 & ai_2 and not real_1 & real_2  # no repeat inside a cycle
    assert _served("ai") == ai_1 | ai_2 and _served("real") == real_1 | real_2

    round_advance_due(user=None)  # the set of a day is fixed
    assert Challenge.objects.count() == 2  # layers: allow test
    assert _ids(today) == (ai_1, real_1)


def test_today_is_prepared_whatever_the_hour(staff, clock):
    contents_make(staff, ai=8, real=8)
    clock(10, 23, 30)
    round_advance_due(user=None)
    assert [(c.date.day, c.status) for c in Challenge.objects.order_by("date")] == [(10, "open"), (11, "draft")]  # layers: allow test


def test_choice_is_random(staff, clock):
    contents_make(staff, ai=30, real=4)
    picks = set()
    for _ in range(5):
        challenge = round_prepare_day(user=None, day=_day(10))
        picks.add(frozenset(_ids(challenge)[0]))
        challenge.delete()
    assert len(picks) > 1


def test_day_prepared_by_admin_is_kept_and_marked_served(staff, clock):
    ai, real = contents_make(staff, ai=8, real=8)
    mine = challenge_make(staff, ai[:2], real[:1], day=_day(10))
    assert round_prepare_day(user=None, day=_day(10)) is None
    assert _ids(mine) == ({ai[0].id, ai[1].id}, {real[0].id})
    assert _served("ai") == {ai[0].id, ai[1].id} and _served("real") == {real[0].id}


def test_failed_day_changes_no_flag(staff, clock):
    ai, real = contents_make(staff, ai=4, real=3)  # too few real images
    assert round_prepare_day(user=None, day=_day(10)) is None
    assert _served("ai") == set() and _served("real") == set()

    content_create(user=staff, image=image_upload(), origin="real")
    content_remove(user=staff, content_id=ai[0].id)  # now too few AI images
    assert round_prepare_day(user=None, day=_day(10)) is None
    assert _served("ai") == set() and _served("real") == set()
    assert Challenge.objects.count() == 0  # layers: allow test


def test_only_staff_can_prepare(player, clock):
    with pytest.raises(PermissionDenied):
        round_prepare_day(user=player, day=_day(10))


def test_partial_last_cycle_uses_leftovers_first(staff, clock):
    ai, real = contents_make(staff, ai=6, real=8)
    day_1 = round_prepare_day(user=None, day=_day(10))
    day_2 = round_prepare_day(user=None, day=_day(11))
    ai_1, ai_2 = _ids(day_1)[0], _ids(day_2)[0]
    leftovers = {c.id for c in ai} - ai_1
    assert len(leftovers) == 2 and leftovers <= ai_2  # the two images left in the cycle come first
    assert len(ai_2) == 4  # a day never holds the same image twice
    assert len(ai_2 & ai_1) == 2  # the rest was filled from the new cycle
    assert _served("ai") == ai_2  # the new cycle starts with day 2's images
    assert _ids(day_1)[1].isdisjoint(_ids(day_2)[1])  # real: 8 images, no reset yet


def test_new_cycle_prefers_images_outside_the_last_days(staff, clock):
    ai, real = contents_make(staff, ai=6, real=4)
    day_1 = round_prepare_day(user=None, day=_day(1))
    day_2 = round_prepare_day(user=None, day=_day(1, month=2))  # a month later: day 1 is not recent
    ai_1, ai_2 = _ids(day_1)[0], _ids(day_2)[0]
    assert {c.id for c in ai} - ai_1 <= ai_2 and len(ai_2) == 4


def test_pools_of_different_size_cycle_independently(staff, clock):
    ai, real = contents_make(staff, ai=5, real=12)
    days = [round_prepare_day(user=None, day=_day(10 + n)) for n in range(3)]
    ai_sets = [_ids(c)[0] for c in days]
    real_sets = [_ids(c)[1] for c in days]
    assert all(len(s) == 4 for s in ai_sets + real_sets)
    assert not real_sets[0] & real_sets[1] and not real_sets[1] & real_sets[2]
    assert not real_sets[0] & real_sets[2]  # 12 images last exactly three days
    assert _served("real") == {c.id for c in real}
    assert len(_served("ai")) == 4  # 5 images: the AI cycle restarted twice, the real one never
    stats = content_pool_stats(user=None)
    assert stats == {"ai": 1, "real": 0, "ai_total": 5, "real_total": 12}


def test_new_upload_joins_the_running_cycle(staff, clock):
    ai, real = contents_make(staff, ai=5, real=4)
    day_1 = round_prepare_day(user=None, day=_day(10))
    leftover = {c.id for c in ai} - _ids(day_1)[0]
    new = content_create(user=staff, image=image_upload(), origin="ai")
    assert new.served is False
    day_2 = round_prepare_day(user=None, day=_day(11))
    assert leftover | {new.id} <= _ids(day_2)[0]


def test_removed_images_are_never_chosen(staff, clock):
    ai, real = contents_make(staff, ai=6, real=6)
    removed_ai, removed_real = ai[:2], real[:2]
    for content in [*removed_ai, *removed_real]:
        content_remove(user=staff, content_id=content.id)
    gone = {c.id for c in [*removed_ai, *removed_real]}
    for n in range(4):
        challenge = round_prepare_day(user=None, day=_day(10 + n))
        assert challenge is not None
        assert not (_ids(challenge)[0] | _ids(challenge)[1]) & gone


def test_tiny_pool_falls_back_to_recent_images(staff, clock):
    contents_make(staff, ai=4, real=4)
    day_1 = round_prepare_day(user=None, day=_day(10))
    day_2 = round_prepare_day(user=None, day=_day(11))  # every image was shown yesterday: last resort
    assert day_2 is not None and _ids(day_2) == _ids(day_1)
    assert len(_ids(day_2)[0]) == len(_ids(day_2)[1]) == 4


@pytest.mark.parametrize(("month", "day", "hours"), [(3, 28, 23), (10, 31, 25), (1, 10, 24)])
def test_day_bounds_across_dst(staff, month, day, hours):
    contents_make(staff, ai=4, real=4)
    challenge = round_prepare_day(user=None, day=date(2027, month, day))
    assert timezone.localtime(challenge.opens_at) == timezone.make_aware(datetime(2027, month, day))
    assert timezone.localtime(challenge.closes_at) == timezone.make_aware(datetime(2027, month, day) + timedelta(days=1))
    utc = dt_timezone.utc  # aware subtraction in one zone is wall-clock arithmetic, so compare in UTC
    assert challenge.closes_at.astimezone(utc) - challenge.opens_at.astimezone(utc) == timedelta(hours=hours)


def test_midnight_run_closes_yesterday_and_opens_today(staff, clock):
    contents_make(staff, ai=12, real=12)
    clock(10, 23, 59)
    round_advance_due(user=None)
    assert [(c.date.day, c.status) for c in Challenge.objects.order_by("date")] == [(10, "open"), (11, "draft")]  # layers: allow test

    clock(11, 0, 0)  # the stroke of midnight: one run does both
    lines = round_advance_due(user=None)
    assert [(c.date.day, c.status) for c in Challenge.objects.order_by("date")] == [  # layers: allow test
        (10, "revealed"),
        (11, "open"),
        (12, "draft"),
    ]
    assert any("otvoreno -> otkriveno" in line for line in lines) and any("izrada -> otvoreno" in line for line in lines)


def test_dashboard_pool_and_upcoming(client, staff, clock):
    ai, real = contents_make(staff, ai=13, real=9)
    challenge_make(staff, ai[:1], real[:1], day=_day(11))  # tomorrow, by the admin: marks 1 + 1 as used
    client.force_login(staff)
    body = client.get("/api/backoffice/dashboard/").json()
    assert body["pool"] == {"ai": 12, "real": 8, "ai_total": 13, "real_total": 9, "days": 2}
    assert [row["auto"] for row in body["upcoming"]] == [True, False, True, True, True, True, True]

    clock(10, 17)
    assert client.get("/api/backoffice/dashboard/").json()["upcoming"][0]["auto"] is True  # today, whatever the hour


def test_dashboard_auto_needs_four_of_each(client, staff, clock):
    contents_make(staff, ai=4, real=3)
    client.force_login(staff)
    body = client.get("/api/backoffice/dashboard/").json()
    assert body["pool"]["days"] == 0 and not any(row["auto"] for row in body["upcoming"])


def test_day_is_prepared_under_the_pool_lock(staff, clock, monkeypatch):
    """A parallel `game_advance` must wait on the pool lock before it looks whether the day exists, or it would
    pick images for a day that another run prepares at the same moment and then fail on the unique date."""
    from apps.game import services

    contents_make(staff, ai=8, real=8)
    calls: list[str] = []
    lock, exists = services.content_pool_lock, services.challenge_upcoming_list
    monkeypatch.setattr(services, "content_pool_lock", lambda **kw: (calls.append("lock"), lock(**kw))[1])
    monkeypatch.setattr(services, "challenge_upcoming_list", lambda **kw: (calls.append("exists"), exists(**kw))[1])
    assert round_prepare_day(user=None, day=_day(10)) is not None
    assert calls[:2] == ["lock", "exists"]


def test_draft_opened_by_a_parallel_run_is_not_reported_as_skipped(staff, clock, monkeypatch):
    """Two `game_advance` runs both read the same due draft; the slower one finds it open and stays quiet."""
    from apps.game import services

    contents_make(staff, ai=8, real=8)
    round_advance_due(user=None)  # today is open now
    today = Challenge.objects.get(date=_day(10))  # layers: allow test
    today.status = Challenge.Status.DRAFT  # what the slower run read before the faster one opened it (not saved)
    monkeypatch.setattr(services, "challenge_due_list", lambda **kw: [today] if kw["now"] else [])
    done = round_advance_due(user=None)
    assert not any("preskočeno" in line for line in done)
