import itertools
from datetime import datetime

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.users.models import User


@pytest.fixture(autouse=True)
def _media_root(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path / "media"


@pytest.fixture(autouse=True)
def _today_pinned(monkeypatch):
    """Tests that use the helper dates (2026-12-14) run in the same month: the monthly board depends on 'now'."""
    now = timezone.make_aware(datetime(2026, 12, 15, 12, 0))
    monkeypatch.setattr(timezone, "now", lambda: now)


@pytest.fixture
def client() -> APIClient:
    return APIClient()


@pytest.fixture
def make_user(db):
    numbers = itertools.count()

    def _make(email: str = "igrac@example.com", *, consented: bool = True, staff: bool = False) -> User:
        # numbered, because random nicknames sometimes collide
        user = User.objects.create_user(email=email, nickname=f"Player {10000 + next(numbers)}", is_staff=staff)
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
