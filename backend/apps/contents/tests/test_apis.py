import pytest

from apps.contents.selectors import content_list
from apps.contents.services import content_create
from apps.contents.tests.helpers import image_upload
from apps.contents.serializers import ContentPlayerOutputSerializer

pytestmark = pytest.mark.django_db


def test_player_serializer_never_exposes_origin(staff):
    content = content_create(user=staff, image=image_upload(), origin="ai")
    data = ContentPlayerOutputSerializer(content_list(user=staff), many=True).data
    assert set(data[0]) == {"id", "image_url"}
    assert data[0]["image_url"].startswith("/media/contents/")
    assert content.origin not in str(data[0].values())


def test_report_endpoint(client, player, staff):
    content = content_create(user=staff, image=image_upload(), origin="ai")
    client.force_login(player)
    response = client.post(f"/api/contents/{content.pk}/report/", {"reason": "loše"}, format="json")
    assert response.status_code == 201


def test_report_requires_consent(client, make_user, staff):
    content = content_create(user=staff, image=image_upload(), origin="ai")
    client.force_login(make_user("n@example.com", consented=False))
    assert client.post(f"/api/contents/{content.pk}/report/", {"reason": "x"}, format="json").status_code == 403
