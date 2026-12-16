from django.contrib import admin

from apps.contents.models import Content, Report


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


@admin.register(Content)
class ContentAdmin(ReadOnlyScopedAdmin):
    list_display = ["id", "title", "origin", "category", "is_removed", "served", "created_at"]


@admin.register(Report)
class ReportAdmin(ReadOnlyScopedAdmin):
    list_display = ["id", "content", "user", "status", "created_at"]
