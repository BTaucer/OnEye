class ContentPolicy:
    @staticmethod
    def can_manage(*, user) -> bool:
        """Create, edit, remove content and resolve reports. `None` is the system actor."""
        return user is None or (user.is_authenticated and user.is_staff)
