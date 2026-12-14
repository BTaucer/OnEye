from rest_framework.permissions import BasePermission


class IsConsented(BasePermission):
    """Authenticated, active and consented. Use on every game endpoint."""

    message = "Potrebna je privola"

    def has_permission(self, request, view) -> bool:
        user = request.user
        return bool(user and user.is_authenticated and user.is_active and user.has_consented)
