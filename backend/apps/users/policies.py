from apps.users.models import User


class UserPolicy:
    @staticmethod
    def can_manage_users(*, user: User | None) -> bool:
        """Ban/unban and other staff actions. `None` is the system actor."""
        return user is None or (user.is_authenticated and user.is_staff)
