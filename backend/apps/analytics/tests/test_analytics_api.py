import csv
import io
from datetime import UTC, date, datetime, timedelta

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from apps.analytics.models import ActivityEvent
from apps.analytics.selectors import analytics_overview_get
from apps.challenges.models import Challenge, Submission
from apps.contents.models import Content
from apps.juries.models import JuryItem, Vote
from apps.scores.models import ScoreEntry

pytestmark = pytest.mark.django_db

URL = "/api/backoffice/analytics/"
EXPORT = "/api/backoffice/analytics/export/"


def _challenge(day: date, status: str) -> Challenge:
    now = timezone.now()
    return Challenge.objects.create(
        date=day,
        title="t",
        status=status,
        selection_starts_at=now - timedelta(hours=1),
        selection_ends_at=now + timedelta(hours=1),
        voting_ends_at=now + timedelta(hours=2),
    )


def _item(challenge: Challenge, origin: str, decision: str, position: int) -> JuryItem:
    content = Content.objects.create(image=f"contents/{origin}{position}.webp", origin=origin)
    return JuryItem.objects.create(challenge=challenge, content=content, position=position, decision=decision)


@pytest.fixture
def scenario(make_user):
    """One revealed round (items A..D), one voting round (item E) and 3 jurors.

    A ai/accepted, B real/accepted, C ai/rejected, D real/no_majority, E ai/pending (unrevealed).
    """
    u1, u2, u3 = (make_user(f"u{i}@example.com") for i in (1, 2, 3))
    revealed = _challenge(date(2026, 12, 14), "revealed")
    voting = _challenge(date(2026, 12, 15), "voting")
    a = _item(revealed, "ai", "accepted", 1)
    b = _item(revealed, "real", "accepted", 2)
    c = _item(revealed, "ai", "rejected", 3)
    d = _item(revealed, "real", "no_majority", 4)
    e = _item(voting, "ai", "pending", 1)
    votes = {
        u1: [(a, "accept"), (b, "accept"), (c, "reject"), (d, "reject"), (e, "accept")],
        u2: [(a, "accept"), (b, "reject"), (c, "reject"), (d, "accept")],
        u3: [(a, "reject"), (b, "accept"), (c, "reject")],
    }
    for user, rows in votes.items():
        for item, decision in rows:
            Vote.objects.create(user=user, item=item, decision=decision)
    Vote.objects.update(created_at=datetime(2026, 12, 14, 12, 0, tzinfo=UTC))

    Submission.objects.create(user=u1, challenge=revealed, content=a.content)
    Submission.objects.create(user=u2, challenge=voting, content=e.content)
    Submission.objects.filter(user=u1).update(created_at=datetime(2026, 12, 14, 9, 0, tzinfo=UTC))
    Submission.objects.filter(user=u2).update(created_at=datetime(2026, 12, 15, 9, 0, tzinfo=UTC))

    for user, when in (
        (u1, datetime(2026, 12, 13, 23, 30, tzinfo=UTC)),  # 00:30 on 14 Dec in Zagreb
        (u2, datetime(2026, 12, 14, 10, 0, tzinfo=UTC)),
        (u1, datetime(2026, 12, 14, 11, 0, tzinfo=UTC)),
        (u3, datetime(2026, 12, 15, 10, 0, tzinfo=UTC)),
    ):
        event = ActivityEvent.objects.create(user=user, event="app_open", challenge_id=revealed.id)
        ActivityEvent.objects.filter(pk=event.pk).update(created_at=when)
    ScoreEntry.objects.create(user=u1, challenge=revealed, role="juror", points=3, item=b)
    return {"users": (u1, u2, u3), "revealed": revealed, "voting": voting, "items": (a, b, c, d, e)}


def test_overview_numbers(client, staff, scenario):
    client.force_login(staff)
    body = client.get(URL).json()
    u1, u2, u3 = scenario["users"]
    a, b, c, d, _ = scenario["items"]

    assert body["participation_by_day"] == [
        {"date": "2026-12-14", "active_users": 2, "submissions": 1, "votes": 12},
        {"date": "2026-12-15", "active_users": 1, "submissions": 1, "votes": 0},
    ]
    # revealed votes: 11, correct 7; AI 4/6; real 3/5; decided-item votes 9, agreeing 7
    assert body["detection_accuracy"] == pytest.approx({"overall": 7 / 11, "ai": 4 / 6, "real": 3 / 5})
    assert body["juror_agreement"] == pytest.approx(7 / 9)
    assert body["items"] == {"correct": 2, "incorrect": 1, "no_majority": 1}

    accuracy = {r["pseudonym"]: r for r in body["user_accuracy"]}
    assert set(accuracy) == {str(u.pseudonym) for u in (u1, u2, u3)}
    assert accuracy[str(u1.pseudonym)]["votes"] == 4 and accuracy[str(u1.pseudonym)]["accuracy"] == 0.5
    assert accuracy[str(u2.pseudonym)]["accuracy"] == 0.5
    assert accuracy[str(u3.pseudonym)] == {"pseudonym": str(u3.pseudonym), "votes": 3, "accuracy": 1.0}
    assert [r["votes"] for r in body["user_accuracy"]] == [4, 4, 3]

    fooling = body["most_fooling"]
    assert [f["content_id"] for f in fooling] == [a.content_id, d.content_id, b.content_id, c.content_id]
    assert fooling[0] == {
        "content_id": a.content_id,
        "image_url": "/media/contents/ai1.webp",
        "origin": "ai",
        "fooled_share": pytest.approx(2 / 3),
        "votes": 3,
    }
    assert fooling[1]["fooled_share"] == 0.5 and fooling[3]["fooled_share"] == 0.0


def test_challenge_filter_and_unrevealed_excluded(client, staff, scenario):
    client.force_login(staff)
    unrevealed = client.get(URL, {"challenge_id": scenario["voting"].id}).json()
    assert unrevealed["detection_accuracy"] == {"overall": None, "ai": None, "real": None}
    assert unrevealed["juror_agreement"] is None
    assert unrevealed["items"] == {"correct": 0, "incorrect": 0, "no_majority": 0}
    assert unrevealed["user_accuracy"] == [] and unrevealed["most_fooling"] == []

    revealed = client.get(URL, {"challenge_id": scenario["revealed"].id}).json()
    assert revealed["detection_accuracy"]["overall"] == pytest.approx(7 / 11)


def test_empty_database(client, staff):
    client.force_login(staff)
    body = client.get(URL).json()
    assert body["participation_by_day"] == [] and body["juror_agreement"] is None


def test_staff_only(client, player, scenario):
    assert client.get(URL).status_code == 401
    client.force_login(player)
    assert client.get(URL).status_code == 403
    assert client.get(EXPORT, {"table": "votes"}).status_code == 403


def test_no_personal_data_in_json(client, staff, scenario):
    client.force_login(staff)
    text = client.get(URL).content.decode()
    for user in scenario["users"]:
        assert user.email not in text and user.nickname not in text
        assert str(user.pseudonym) in text


def test_overview_query_count_is_constant(staff, scenario, make_user):
    revealed = scenario["revealed"]
    a = scenario["items"][0]
    with CaptureQueriesContext(connection) as small:
        analytics_overview_get(user=staff)
    for i in range(10):
        user = make_user(f"extra{i}@example.com")
        Vote.objects.create(user=user, item=a, decision="accept")
        ActivityEvent.objects.create(user=user, event="vote", challenge_id=revealed.id)
        _item(revealed, "ai", "rejected", 10 + i)
    with CaptureQueriesContext(connection) as large:
        analytics_overview_get(user=staff)
    assert len(small) == len(large) == 11


def _csv(client, table: str) -> tuple[list[dict], str]:
    response = client.get(EXPORT, {"table": table})
    assert response.status_code == 200
    assert response["Content-Type"].startswith("text/csv")
    assert response["Content-Disposition"].startswith("attachment")
    text = b"".join(response.streaming_content).decode()
    return list(csv.DictReader(io.StringIO(text))), text


def test_export_votes(client, staff, scenario):
    client.force_login(staff)
    rows, text = _csv(client, "votes")
    assert list(rows[0]) == [
        "pseudonym", "challenge_date", "item_id", "content_id", "origin", "decision", "confidence", "correct", "created_at",
    ]
    assert len(rows) == 12
    revealed = [r for r in rows if r["challenge_date"] == "2026-12-14"]
    unrevealed = [r for r in rows if r["challenge_date"] == "2026-12-15"]
    assert len(revealed) == 11 and sum(r["correct"] == "True" for r in revealed) == 7
    assert unrevealed[0]["origin"] == "" and unrevealed[0]["correct"] == ""
    assert {r["origin"] for r in revealed} == {"ai", "real"}
    for user in scenario["users"]:
        assert user.email not in text and user.nickname not in text


def test_export_other_tables(client, staff, scenario):
    client.force_login(staff)
    u1 = scenario["users"][0]
    rows, text = _csv(client, "submissions")
    assert len(rows) == 2 and list(rows[0]) == ["pseudonym", "challenge_date", "content_id", "created_at"]
    rows, _ = _csv(client, "events")
    assert len(rows) == 4 and list(rows[0]) == ["pseudonym", "event", "challenge_id", "created_at"]
    rows, text = _csv(client, "scores")
    assert rows == [
        {"pseudonym": str(u1.pseudonym), "challenge_date": "2026-12-14", "role": "juror", "points": "3",
         "reason": "", "created_at": rows[0]["created_at"]}
    ]
    assert u1.email not in text


def test_export_unknown_table(client, staff):
    client.force_login(staff)
    assert client.get(EXPORT, {"table": "users"}).status_code == 400
    assert client.get(EXPORT).status_code == 400
