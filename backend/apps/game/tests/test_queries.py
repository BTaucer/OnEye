from datetime import date

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from apps.game.services import round_close
from apps.game.tests.helpers import contents_make, round_to_voting, votes_cast

pytestmark = pytest.mark.django_db


def make_round(staff, make_user, n: int, day: date = date(2026, 12, 14)):
    ai, real = contents_make(staff, ai=n, real=n)
    users = [make_user(f"q{n}-{day.day}-{i}@example.com") for i in range(n)]
    challenge = round_to_voting(staff, {u: ai[i] for i, u in enumerate(users)}, ai, real, jury_size=n, day=day)
    return challenge, users, ai, real


def queries(client, user, url) -> int:
    client.force_login(user)
    with CaptureQueriesContext(connection) as ctx:
        response = client.get(url)
    assert response.status_code == 200, response.content
    return len(ctx)


def test_jury_items_query_count(client, staff, make_user, django_assert_num_queries):
    challenge, users, *_ = make_round(staff, make_user, 8)
    client.force_login(users[0])
    # session + user, challenge, membership, items(+content), progress
    with django_assert_num_queries(6):
        assert client.get(f"/api/challenges/{challenge.id}/jury/").status_code == 200


def test_leaderboard_and_scores_query_count(client, staff, make_user, django_assert_num_queries):
    challenge, users, ai, real = make_round(staff, make_user, 8)
    decisions = {c.id: "accept" for c in ai + real}
    for user in users:
        votes_cast(user, challenge, decisions)
    round_close(user=staff, challenge_id=challenge.id)
    client.force_login(users[0])
    with django_assert_num_queries(3):  # session + user, leaderboard
        assert client.get("/api/scores/leaderboard/").status_code == 200
    with django_assert_num_queries(4):  # session + user, my stats, my rank
        assert client.get("/api/scores/me/").status_code == 200


def test_history_query_count(client, staff, make_user, django_assert_num_queries):
    challenge, users, *_ = make_round(staff, make_user, 4)
    round_close(user=staff, challenge_id=challenge.id)
    client.force_login(users[0])
    with django_assert_num_queries(3):  # session + user, history
        assert client.get("/api/challenges/history/").status_code == 200


def test_reveal_query_count(client, staff, make_user, django_assert_num_queries):
    challenge, users, *_ = make_round(staff, make_user, 8)
    round_close(user=staff, challenge_id=challenge.id)
    client.force_login(users[0])
    with django_assert_num_queries(6):
        assert client.get(f"/api/challenges/{challenge.id}/reveal/").status_code == 200


def test_backoffice_challenges_query_count(client, staff, make_user, django_assert_num_queries):
    make_round(staff, make_user, 3)
    client.force_login(staff)
    with django_assert_num_queries(3):  # session + user, challenges
        assert client.get("/api/backoffice/challenges/").status_code == 200


def test_backoffice_detail_and_dashboard_do_not_grow(client, staff, make_user):
    challenge, *_ = make_round(staff, make_user, 3)
    small = queries(client, staff, f"/api/backoffice/challenges/{challenge.id}/")
    small_dash = queries(client, staff, "/api/backoffice/dashboard/")
    challenge, *_ = make_round(staff, make_user, 9, date(2026, 12, 15))
    # a second, bigger round: counts per round must not depend on the number of rows
    assert queries(client, staff, f"/api/backoffice/challenges/{challenge.id}/") == small
    assert queries(client, staff, "/api/backoffice/dashboard/") == small_dash
