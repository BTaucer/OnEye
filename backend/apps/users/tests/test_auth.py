import pytest

from apps.analytics.models import ActivityEvent
from apps.users.models import User

pytestmark = pytest.mark.django_db


def test_me_requires_login(client):
    assert client.get("/api/auth/me/").status_code == 401


def test_config_sets_csrf_cookie(client, settings):
    settings.DEV_LOGIN = True
    settings.GOOGLE_CLIENT_ID = ""
    response = client.get("/api/auth/config/")
    assert response.json() == {"google_client_id": None, "dev_login_enabled": True, "invite_required": False}
    assert "csrftoken" in response.cookies


def test_dev_login_disabled_is_404(client, settings):
    settings.DEV_LOGIN = False
    assert client.post("/api/auth/dev-login/", {"email": "a@b.hr"}, format="json").status_code == 404


def test_dev_login_creates_user_and_session(client, settings):
    settings.DEV_LOGIN = True
    response = client.post("/api/auth/dev-login/", {"email": "A@B.hr"}, format="json")
    assert response.status_code == 200
    body = response.json()
    assert body["email"] == "a@b.hr"
    assert body["has_consented"] is False
    assert body["nickname"]
    me = client.get("/api/auth/me/")
    assert me.status_code == 200
    assert ActivityEvent.objects.filter(event="login", user__email="a@b.hr").count() == 1
    assert User.objects.get(email="a@b.hr").last_seen_at is not None


def test_invite_code_required_for_new_accounts_only(client, settings, make_user):
    settings.DEV_LOGIN = True
    settings.INVITE_CODE = "tajna"
    make_user("old@example.com")
    assert client.post("/api/auth/dev-login/", {"email": "new@example.com"}, format="json").status_code == 400
    ok = client.post("/api/auth/dev-login/", {"email": "new@example.com", "invite_code": "tajna"}, format="json")
    assert ok.status_code == 200
    # existing account does not need the code
    assert client.post("/api/auth/dev-login/", {"email": "old@example.com"}, format="json").status_code == 200
    assert client.get("/api/auth/config/").json()["invite_required"] is True


def test_banned_user_cannot_login(client, settings, make_user):
    settings.DEV_LOGIN = True
    user = make_user("ban@example.com")
    user.is_active = False
    user.save()
    assert client.post("/api/auth/dev-login/", {"email": "ban@example.com"}, format="json").status_code == 403


def test_google_login_uses_verified_token(client, settings, monkeypatch):
    from apps.users.google import GoogleIdentity

    monkeypatch.setattr(
        "apps.users.services.google_identity_verify",
        lambda *, credential: GoogleIdentity(sub="sub-1", email="g@example.com"),
    )
    response = client.post("/api/auth/google/", {"credential": "tok"}, format="json")
    assert response.status_code == 200
    assert User.objects.get(email="g@example.com").google_sub == "sub-1"


def test_google_login_rejects_bad_token(client, settings):
    settings.GOOGLE_CLIENT_ID = "cid"
    assert client.post("/api/auth/google/", {"credential": "garbage"}, format="json").status_code == 400


def test_login_enforces_csrf(settings):
    from rest_framework.test import APIClient

    settings.DEV_LOGIN = True
    strict = APIClient(enforce_csrf_checks=True)
    assert strict.post("/api/auth/dev-login/", {"email": "a@b.hr"}, format="json").status_code == 403


def test_logout(client, player):
    client.force_login(player)
    assert client.post("/api/auth/logout/").status_code == 204
    assert client.get("/api/auth/me/").status_code == 401
