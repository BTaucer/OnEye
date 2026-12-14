import pytest

from apps.analytics.models import ActivityEvent

pytestmark = pytest.mark.django_db


def test_client_may_post_allowed_event(client, player):
    client.force_login(player)
    response = client.post("/api/analytics/events/", {"event": "challenge_view", "challenge_id": 3}, format="json")
    assert response.status_code == 204
    assert ActivityEvent.objects.get().challenge_id == 3


@pytest.mark.parametrize("event", ["vote", "submission", "login", "nope"])
def test_client_cannot_post_server_events(client, player, event):
    client.force_login(player)
    assert client.post("/api/analytics/events/", {"event": event}, format="json").status_code == 400
    assert not ActivityEvent.objects.exists()


def test_events_require_login(client):
    assert client.post("/api/analytics/events/", {"event": "app_open"}, format="json").status_code == 401
