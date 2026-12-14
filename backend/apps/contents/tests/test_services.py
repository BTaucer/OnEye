import re

import pytest
from django.core.exceptions import PermissionDenied
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image

from apps.contents.models import Content
from apps.contents.services import content_create, content_remove, content_update, report_create, report_resolve
from apps.core.exceptions import ApplicationError
from apps.contents.tests.helpers import image_upload

pytestmark = pytest.mark.django_db


def test_upload_reencodes_to_webp_without_exif(staff):
    content = content_create(user=staff, image=image_upload("JPEG", exif=True, name="IMG_secret"), origin="ai")
    assert re.fullmatch(r"contents/[0-9a-f-]{36}\.webp", content.image.name)
    with Image.open(content.image.path) as saved:
        assert saved.format == "WEBP"
        assert not saved.getexif()
        assert "exif" not in saved.info


@pytest.mark.parametrize("fmt", ["PNG", "WEBP"])
def test_upload_accepts_png_and_webp(staff, fmt):
    assert content_create(user=staff, image=image_upload(fmt), origin="real").pk


def test_upload_rejects_non_image(staff):
    bad = SimpleUploadedFile("a.jpg", b"not an image", content_type="image/jpeg")
    with pytest.raises(ApplicationError):
        content_create(user=staff, image=bad, origin="ai")


def test_upload_rejects_wrong_format(staff):
    with pytest.raises(ApplicationError):
        content_create(user=staff, image=image_upload("GIF"), origin="ai")


def test_upload_rejects_too_large(staff):
    big = SimpleUploadedFile("a.png", b"0" * (10 * 1024 * 1024 + 1))
    with pytest.raises(ApplicationError):
        content_create(user=staff, image=big, origin="ai")


def test_normal_user_cannot_manage(player):
    with pytest.raises(PermissionDenied):
        content_create(user=player, image=image_upload(), origin="ai")


def test_update_and_remove(staff):
    content = content_create(user=staff, image=image_upload(), origin="ai", title="a")
    updated = content_update(user=staff, content_id=content.pk, data={"title": "b", "origin": "real"})
    assert (updated.title, updated.origin) == ("b", "real")
    assert content_remove(user=staff, content_id=content.pk).is_removed


def test_report_resolve_can_remove_content(player, staff):
    content = content_create(user=staff, image=image_upload(), origin="ai")
    report = report_create(user=player, content_id=content.pk, reason="neprimjereno")
    with pytest.raises(PermissionDenied):
        report_resolve(user=player, report_id=report.pk)
    resolved = report_resolve(user=staff, report_id=report.pk, remove_content=True)
    assert resolved.status == "resolved"
    assert Content.objects.get(pk=content.pk).is_removed
    with pytest.raises(ApplicationError):
        report_resolve(user=staff, report_id=report.pk)


def test_duplicate_open_report_rejected(player, staff):
    from django.core.exceptions import ValidationError

    content = content_create(user=staff, image=image_upload(), origin="ai")
    report_create(user=player, content_id=content.pk, reason="a")
    with pytest.raises(ValidationError):
        report_create(user=player, content_id=content.pk, reason="b")
