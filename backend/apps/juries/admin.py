from django.contrib import admin

from apps.juries.models import JuryItem, JuryMember, Vote


class ReadOnlyScopedAdmin(admin.ModelAdmin):
    """Read-only fallback view; writes go through services."""

    def get_queryset(self, request):
        return super().get_queryset(request).visible_to(request.user)

    def has_add_permission(self, request) -> bool:
        return False

    def has_change_permission(self, request, obj=None) -> bool:
        return False

    def has_delete_permission(self, request, obj=None) -> bool:
        return False


@admin.register(JuryItem)
class JuryItemAdmin(ReadOnlyScopedAdmin):
    list_display = ["id", "challenge", "content", "position", "accept_count", "reject_count", "decision"]


@admin.register(JuryMember)
class JuryMemberAdmin(ReadOnlyScopedAdmin):
    list_display = ["id", "challenge", "user"]


@admin.register(Vote)
class VoteAdmin(ReadOnlyScopedAdmin):
    list_display = ["id", "item", "user", "decision", "confidence", "created_at"]
