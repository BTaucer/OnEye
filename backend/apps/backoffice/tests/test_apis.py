import pytest

from apps.contents.services import content_create
from apps.contents.tests.helpers import image_upload

pytestmark = pytest.mark.django_db

STAFF_GETS = ["/api/backoffice/contents/", "/api/backoffice/users/", "/api/backoffice/reports/"]


@pytest.mark.parametrize("url", STAFF_GETS)
def test_staff_only(client, player, staff, url):
    assert client.get(url).status_code == 401
    client.force_login(player)
    assert client.get(url).status_code == 403
    client.force_login(staff)
    assert client.get(url).status_code == 200


def test_normal_user_cannot_post(client, player):
    client.force_login(player)
    assert client.post("/api/backoffice/users/1/ban/").status_code == 403
    assert client.post("/api/backoffice/contents/create/").status_code == 403


def test_content_flow(client, staff):
    client.force_login(staff)
    created = client.post(
        "/api/backoffice/contents/create/",
        {"image": image_upload(), "origin": "ai", "title": "t", "category": "c"},
        format="multipart",
    )
    assert created.status_code == 201
    cid = created.json()["id"]
    listed = client.get("/api/backoffice/contents/?origin=ai").json()
    assert listed[0]["origin"] == "ai" and listed[0]["used_in_count"] == 0
    assert client.post(f"/api/backoffice/contents/{cid}/update/", {"title": "n"}, format="json").json()["title"] == "n"
    assert client.post(f"/api/backoffice/contents/{cid}/remove/").status_code == 200
    assert client.get("/api/backoffice/contents/").json() == []
    assert len(client.get("/api/backoffice/contents/?include_removed=true").json()) == 1


def test_upload_rejects_garbage(client, staff):
    from django.core.files.uploadedfile import SimpleUploadedFile

    client.force_login(staff)
    response = client.post(
        "/api/backoffice/contents/create/",
        {"image": SimpleUploadedFile("a.jpg", b"zzz"), "origin": "ai"},
        format="multipart",
    )
    assert response.status_code == 400


def test_ban_unban_and_report_flow(client, staff, player):
    client.force_login(staff)
    assert client.post(f"/api/backoffice/users/{player.pk}/ban/").json()["is_active"] is False
    assert client.post(f"/api/backoffice/users/{player.pk}/unban/").json()["is_active"] is True
    assert client.post(f"/api/backoffice/users/{staff.pk}/ban/").status_code == 400
    content = content_create(user=staff, image=image_upload(), origin="ai")
    client.force_login(player)
    rid = client.post(f"/api/contents/{content.pk}/report/", {"reason": "r"}, format="json").json()["id"]
    client.force_login(staff)
    assert client.get("/api/backoffice/reports/").json()[0]["reason"] == "r"
    assert client.post(f"/api/backoffice/reports/{rid}/resolve/", {"remove_content": True}, format="json").status_code == 200


def test_media_is_served(client, staff):
    content = content_create(user=staff, image=image_upload(), origin="ai")
    response = client.get(content.image.url)
    assert response.status_code == 200
