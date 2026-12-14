from datetime import date, timedelta

import pytest
from django.utils import timezone

from apps.analytics.selectors import analytics_overview_get
from apps.challenges.models import Challenge, Submission
from apps.contents.models import Content
from apps.juries.models import JuryItem, Vote

pytestmark = pytest.mark.django_db

URL = "/api/backoffice/analytics/"


def _day(day: date, *, ai_decision: str, status: str = "revealed") -> tuple[JuryItem, JuryItem]:
    now = timezone.now()
    challenge = Challenge.objects.create(
        date=day,
        title="t",
        status=status,
        selection_starts_at=now - timedelta(hours=3),
        selection_ends_at=now - timedelta(hours=2),
        voting_ends_at=now - timedelta(hours=1),
    )
    ai = Content.objects.create(image=f"contents/ai{day}.webp", origin="ai")
    real = Content.objects.create(image=f"contents/real{day}.webp", origin="real")
    return (
        JuryItem.objects.create(challenge=challenge, content=ai, position=1, decision=ai_decision),
        JuryItem.objects.create(challenge=challenge, content=real, position=2, decision="accepted"),
    )


def _vote(user, item: JuryItem, decision: str) -> None:
    Vote.objects.create(user=user, item=item, decision=decision)


def _pick(user, item: JuryItem) -> None:
    Submission.objects.create(user=user, challenge=item.challenge, content=item.content)


@pytest.fixture
def scenario(make_user, staff):
    """Three revealed days; A improves (0 -> 1), B declines (1 -> 0.5), C votes one day, staff votes (ignored)."""
    a, b, c = make_user("a@example.com"), make_user("b@example.com"), make_user("c@example.com")
    (ai1, real1), (ai2, real2), (ai3, real3) = (
        _day(date(2026, 12, 10), ai_decision="accepted"),
        _day(date(2026, 12, 11), ai_decision="rejected"),
        _day(date(2026, 12, 12), ai_decision="rejected"),
    )
    # day 1: A wrong x2, B right x2, staff votes are ignored
    _vote(a, ai1, "accept"); _vote(a, real1, "reject")
    _vote(b, ai1, "reject"); _vote(b, real1, "accept")
    _vote(staff, ai1, "reject"); _vote(staff, real1, "accept")
    # day 2: A right x2, C: wrong on AI, right on real
    _vote(a, ai2, "reject"); _vote(a, real2, "accept")
    _vote(c, ai2, "accept"); _vote(c, real2, "accept")
    # day 3: A right x2, B wrong on AI, right on real
    _vote(a, ai3, "reject"); _vote(a, real3, "accept")
    _vote(b, ai3, "accept"); _vote(b, real3, "accept")
    # picks: day1 A and B (accepted -> fooled) + staff; day2 A and C (rejected); day3 B (rejected)
    for user in (a, b, staff):
        _pick(user, ai1)
    for user in (a, c):
        _pick(user, ai2)
    _pick(b, ai3)
    # a round still in voting is excluded entirely
    open_ai, open_real = _day(date(2026, 12, 13), ai_decision="pending", status="voting")
    _vote(a, open_ai, "reject")
    return {"ai": (ai1, ai2, ai3), "real": (real1, real2, real3), "users": (a, b, c)}


def test_accuracy_by_day(staff, scenario):
    days = analytics_overview_get(user=staff)["accuracy_by_day"]
    assert [d["date"] for d in days] == ["2026-12-10", "2026-12-11", "2026-12-12"]
    expected = [(4, 0.5, 2, 1.0), (4, 0.75, 2, 0.0), (4, 0.75, 1, 0.0)]
    for day, (votes, accuracy, picks, fooled) in zip(days, expected):
        assert day["votes"] == votes
        assert day["jury_accuracy"] == pytest.approx(accuracy)
        assert day["picks"] == picks
        assert day["fooled_share"] == pytest.approx(fooled)


def test_learning(staff, scenario):
    learning = analytics_overview_get(user=staff)["learning"]
    assert learning["users_compared"] == 2  # A and B; C voted one day, staff never counts
    assert learning["users_improved"] == 1  # A
    assert learning["first_day_accuracy"] == pytest.approx(0.5)  # (0 + 1) / 2
    assert learning["last_day_accuracy"] == pytest.approx(0.75)  # (1 + 0.5) / 2


def test_learning_without_data(staff):
    assert analytics_overview_get(user=staff)["learning"] == {
        "first_day_accuracy": None,
        "last_day_accuracy": None,
        "users_improved": 0,
        "users_compared": 0,
    }
    assert analytics_overview_get(user=staff)["accuracy_by_day"] == []
    assert analytics_overview_get(user=staff)["content_accuracy"] == []


def test_content_accuracy_hardest_first(staff, scenario):
    rows = analytics_overview_get(user=staff)["content_accuracy"]
    ai1, ai2, ai3 = scenario["ai"]
    real1, real2, real3 = scenario["real"]
    assert [r["content_id"] for r in rows] == [
        ai1.content_id, real1.content_id, ai2.content_id, ai3.content_id, real2.content_id, real3.content_id,
    ]
    assert [r["correct_share"] for r in rows] == pytest.approx([0.5, 0.5, 0.5, 0.5, 1.0, 1.0])
    assert [r["votes"] for r in rows] == [2] * 6
    assert [r["rounds"] for r in rows] == [1] * 6
    # majority decision correct: accepted AI is wrong, accepted real / rejected AI are right
    assert [r["decision_correct_count"] for r in rows] == [0, 1, 1, 1, 1, 1]
    assert rows[0]["origin"] == "ai" and rows[0]["image_url"].endswith(f"ai2026-12-10.webp")
    assert set(rows[0]) == {"content_id", "image_url", "origin", "votes", "correct_share", "decision_correct_count", "rounds"}


def test_staff_excluded_from_user_accuracy(staff, scenario):
    pseudonyms = {r["pseudonym"] for r in analytics_overview_get(user=staff)["user_accuracy"]}
    assert str(staff.pseudonym) not in pseudonyms and len(pseudonyms) == 3


def test_new_blocks_in_api_and_query_count_constant(client, staff, scenario, make_user, django_assert_num_queries):
    client.force_login(staff)
    body = client.get(URL).json()
    assert {"accuracy_by_day", "learning", "content_accuracy"} <= set(body)
    baseline = 11
    with django_assert_num_queries(baseline + 2):  # + session and user
        client.get(URL)
    ai1, *_ = scenario["ai"]
    for i in range(10):
        user = make_user(f"extra{i}@example.com")
        _vote(user, ai1, "accept")
        _vote(user, scenario["real"][2], "accept")
    with django_assert_num_queries(baseline + 2):
        client.get(URL)
