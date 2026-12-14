from django.contrib import admin

from apps.challenges.models import Challenge, Submission


class ReadOnlyScopedAdmin(admin.ModelAdmin):
    """Read-only fallback view; writes go through the backoffice API / services."""

    def get_queryset(self, request):
        return super().get_queryset(request).visible_to(request.user)

    def has_add_permission(self, request) -> bool:
        return False

    def has_change_permission(self, request, obj=None) -> bool:
        return False

    def has_delete_permission(self, request, obj=None) -> bool:
        return False


@admin.register(Challenge)
class ChallengeAdmin(ReadOnlyScopedAdmin):
    list_display = ["id", "date", "title", "status", "selection_ends_at", "voting_ends_at"]


@admin.register(Submission)
class SubmissionAdmin(ReadOnlyScopedAdmin):
    list_display = ["id", "challenge", "user", "content", "created_at"]
