from django.conf import settings
from django.contrib import admin
from django.http import JsonResponse
from django.urls import include, path, re_path
from django.views.static import serve



def media_serve(request, path: str):
    return serve(request, path, document_root=settings.MEDIA_ROOT)


urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/health/", lambda request: JsonResponse({"status": "ok"})),
    path("api/auth/", include("apps.users.urls_auth")),
    path("api/users/", include("apps.users.urls")),
    path("api/contents/", include("apps.contents.urls")),
    path("api/game/", include("apps.game.urls")),
    path("api/challenges/", include("apps.challenges.urls")),
    path("api/challenges/", include("apps.juries.urls")),
    path("api/challenges/", include("apps.game.urls_challenges")),
    path("api/scores/", include("apps.scores.urls")),
    path("api/analytics/", include("apps.analytics.urls")),
    path("api/backoffice/", include("apps.backoffice.urls")),
    # Uploaded images are served by Django in every environment (proxied by Next).
    re_path(r"^media/(?P<path>.*)$", media_serve),
]
