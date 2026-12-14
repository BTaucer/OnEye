import pytest
from rest_framework.test import APIClient

from apps.users.models import User


@pytest.fixture(autouse=True)
def _media_root(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path / "media"


@pytest.fixture
def client() -> APIClient:
    return APIClient()


@pytest.fixture
def make_user(db):
    def _make(email: str = "igrac@example.com", *, consented: bool = True, staff: bool = False) -> User:
        user = User.objects.create_user(email=email, is_staff=staff)
        if consented:
            user.consented_at = user.date_joined
            user.save(update_fields=["consented_at"])
        return user

    return _make


@pytest.fixture
def player(make_user) -> User:
    return make_user()


@pytest.fixture
def staff(make_user) -> User:
    return make_user("admin@example.com", staff=True)
