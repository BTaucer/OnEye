from django.shortcuts import get_object_or_404

from apps.users.models import User, UserQuerySet


def user_list(*, user) -> UserQuerySet:
    return User.objects.visible_to(user).order_by("-date_joined", "-id")


def user_get(*, user, user_id: int, for_update: bool = False) -> User:
    qs = User.objects.visible_to(user)
    if for_update:
        qs = qs.select_for_update()
    return get_object_or_404(qs, pk=user_id)


def user_find_by_email(*, user, email: str) -> User | None:
    return User.objects.visible_to(user).filter(email__iexact=email).first()


def user_find_by_google_sub(*, user, google_sub: str) -> User | None:
    return User.objects.visible_to(user).filter(google_sub=google_sub).first()


def user_nickname_taken(*, nickname: str, exclude_user_id: int | None = None) -> bool:
    qs = User.objects.visible_to(None).filter(nickname__iexact=nickname)
    if exclude_user_id is not None:
        qs = qs.exclude(pk=exclude_user_id)
    return qs.exists()
