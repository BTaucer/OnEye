import re

import pytest
from django.core.management import call_command

from apps.core.exceptions import ApplicationError
from apps.users.models import User
from apps.users.nicknames import nickname_generate
from apps.users.selectors import user_list
from apps.users.services import user_create

pytestmark = pytest.mark.django_db


def test_consent(client, make_user):
    user = make_user("c@example.com", consented=False)
    client.force_login(user)
    response = client.post("/api/users/me/consent/")
    assert response.status_code == 200
    assert response.json()["has_consented"] is True


def test_is_consented_permission_blocks_unconsented(client, make_user):
    client.force_login(make_user("c@example.com", consented=False))
    response = client.post("/api/analytics/events/", {"event": "app_open"}, format="json")
    assert response.status_code == 403
    assert response.json()["message"] == "Potrebna je privola"


def test_nickname_update_and_uniqueness(client, player, make_user):
    make_user("other@example.com")
    User.objects.filter(email="other@example.com").update(nickname="Zauzet1")
    client.force_login(player)
    assert client.post("/api/users/me/update/", {"nickname": "Zauzet1"}, format="json").status_code == 400
    assert client.post("/api/users/me/update/", {"nickname": "x!"}, format="json").status_code == 400
    ok = client.post("/api/users/me/update/", {"nickname": "Novi_Nadimak"}, format="json")
    assert ok.json()["nickname"] == "Novi_Nadimak"


def test_delete_account(client, player):
    client.force_login(player)
    assert client.post("/api/users/me/delete/").status_code == 204
    assert not User.objects.filter(pk=player.pk).exists()
    assert client.get("/api/auth/me/").status_code == 401


def test_nickname_generator_format():
    for _ in range(500):
        assert re.fullmatch(r"Player [1-9]\d{4}", nickname_generate())


def test_created_users_get_unique_player_nicknames(db):
    users = [user_create(email=f"u{i}@example.com") for i in range(30)]
    nicks = [u.nickname for u in users]
    assert len(set(nicks)) == 30
    assert all(re.fullmatch(r"Player [1-9]\d{4}", n) for n in nicks)


def test_nickname_generation_gives_up(db, monkeypatch):
    user_create(email="a@example.com")
    taken = User.objects.get().nickname
    monkeypatch.setattr("apps.users.services.nickname_generate", lambda: taken)
    with pytest.raises(ApplicationError):
        user_create(email="b@example.com")


def test_users_make_staff_command(player):
    call_command("users_make_staff", email=player.email)
    player.refresh_from_db()
    assert player.is_staff


def test_user_list_scoping_and_queries(player, staff, django_assert_num_queries):
    assert list(user_list(user=player)) == [player]
    with django_assert_num_queries(1):
        assert len(list(user_list(user=staff))) == 2
