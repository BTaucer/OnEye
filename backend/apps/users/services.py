import secrets
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import login, logout
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import Http404
from django.utils import timezone

from apps.analytics.services import activity_event_record
from apps.core.exceptions import ApplicationError
from apps.users.google import google_identity_verify
from apps.users.models import User
from apps.users.nicknames import nickname_generate
from apps.users.policies import UserPolicy
from apps.users.selectors import (
    user_find_by_email,
    user_find_by_google_sub,
    user_get,
    user_nickname_taken,
)

LAST_SEEN_INTERVAL = timedelta(minutes=5)
SESSION_BACKEND = "django.contrib.auth.backends.ModelBackend"


def _invite_check(*, invite_code: str | None) -> None:
    expected = settings.INVITE_CODE
    if expected and not secrets.compare_digest((invite_code or "").encode(), expected.encode()):
        raise ApplicationError("Pozivni kod nije ispravan.")


NICKNAME_ATTEMPTS = 20


def _nickname_unique_generate() -> str:
    for _ in range(NICKNAME_ATTEMPTS):
        nickname = nickname_generate()
        if not user_nickname_taken(nickname=nickname):
            return nickname
    raise ApplicationError("Nije moguće generirati nadimak.")


@transaction.atomic
def user_create(*, email: str, google_sub: str | None = None) -> User:
    return User.objects.create_user(
        email=email, nickname=_nickname_unique_generate(), google_sub=google_sub
    )


def user_session_start(*, request, user: User) -> User:
    if not user.is_active:
        raise PermissionDenied("Račun je blokiran.")
    login(request, user, backend=SESSION_BACKEND)
    user.last_seen_at = timezone.now()
    user.save(update_fields=["last_seen_at"])
    activity_event_record(user=user, event="login")
    return user


@transaction.atomic
def user_login_google(*, request, credential: str, invite_code: str | None = None) -> User:
    identity = google_identity_verify(credential=credential)
    user = user_find_by_google_sub(user=None, google_sub=identity.sub)
    if user is None:
        user = user_find_by_email(user=None, email=identity.email)
        if user is None:
            _invite_check(invite_code=invite_code)
            user = user_create(email=identity.email, google_sub=identity.sub)
        elif user.google_sub is None:
            user.google_sub = identity.sub
            user.save(update_fields=["google_sub"])
    return user_session_start(request=request, user=user)


@transaction.atomic
def user_login_dev(*, request, email: str, invite_code: str | None = None) -> User:
    if not settings.DEV_LOGIN:
        raise Http404
    email = email.lower()
    user = user_find_by_email(user=None, email=email)
    if user is None:
        _invite_check(invite_code=invite_code)
        user = user_create(email=email)
    return user_session_start(request=request, user=user)


def user_logout(*, request) -> None:
    logout(request)


def user_last_seen_touch(*, user: User) -> None:
    now = timezone.now()
    if user.last_seen_at is None or now - user.last_seen_at >= LAST_SEEN_INTERVAL:
        user.last_seen_at = now
        user.save(update_fields=["last_seen_at"])


@transaction.atomic
def user_consent_give(*, user: User) -> User:
    user = user_get(user=user, user_id=user.pk, for_update=True)
    if user.consented_at is None:
        user.consented_at = timezone.now()
        user.save(update_fields=["consented_at"])
    return user


@transaction.atomic
def user_nickname_update(*, user: User, nickname: str) -> User:
    user = user_get(user=user, user_id=user.pk, for_update=True)
    if user_nickname_taken(nickname=nickname, exclude_user_id=user.pk):
        raise ApplicationError("Nadimak je već zauzet.")
    user.nickname = nickname
    user.full_clean(exclude=["password"])
    user.save(update_fields=["nickname"])
    return user


@transaction.atomic
def user_delete(*, request, user: User) -> None:
    user = user_get(user=user, user_id=user.pk, for_update=True)
    logout(request)
    user.delete()


@transaction.atomic
def user_ban(*, user: User | None, user_id: int) -> User:
    return _user_active_set(user=user, user_id=user_id, is_active=False)


@transaction.atomic
def user_unban(*, user: User | None, user_id: int) -> User:
    return _user_active_set(user=user, user_id=user_id, is_active=True)


def _user_active_set(*, user: User | None, user_id: int, is_active: bool) -> User:
    if not UserPolicy.can_manage_users(user=user):
        raise PermissionDenied
    target = user_get(user=user, user_id=user_id, for_update=True)
    if not is_active and (user is not None and target.pk == user.pk):
        raise ApplicationError("Ne možete blokirati vlastiti račun.")
    target.is_active = is_active
    target.save(update_fields=["is_active"])
    return target


@transaction.atomic
def user_make_staff(*, email: str) -> User:
    user = user_find_by_email(user=None, email=email)
    if user is None:
        raise ApplicationError(f"Korisnik {email} ne postoji.")
    user.is_staff = True
    user.save(update_fields=["is_staff"])
    return user
