from django.core.exceptions import PermissionDenied


def manage_check(*, user) -> None:
    """`None` is the system actor."""
    if user is not None and not (user.is_authenticated and user.is_staff):
        raise PermissionDenied("Samo administrator može upravljati krugovima.")
