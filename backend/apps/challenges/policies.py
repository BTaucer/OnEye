from django.core.exceptions import PermissionDenied


class ChallengePolicy:
    @staticmethod
    def can_play(*, user) -> bool:
        return bool(user and user.is_authenticated and user.is_active and user.has_consented)

    @staticmethod
    def can_manage(*, user) -> bool:
        """`None` is the system actor."""
        return user is None or bool(user.is_authenticated and user.is_staff)


def player_check(*, user) -> None:
    if user is not None and user.is_authenticated and user.is_staff:
        raise PermissionDenied("Administratori ne sudjeluju u igri.")
    if not ChallengePolicy.can_play(user=user):
        raise PermissionDenied("Potrebna je privola")


def manage_check(*, user) -> None:
    if not ChallengePolicy.can_manage(user=user):
        raise PermissionDenied("Samo administrator može upravljati izazovima.")
