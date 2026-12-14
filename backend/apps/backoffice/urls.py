from django.urls import include, path

app_name = "backoffice"

# One url module per area. Agent B adds `urls_game` (dashboard, challenges, adjust-points, user
# stats) and agent C adds `urls_analytics`; each module exports `urlpatterns`.
urlpatterns = [
    path("", include("apps.backoffice.urls_contents")),
    path("", include("apps.backoffice.urls_users")),
    path("", include("apps.backoffice.urls_reports")),
    path("", include("apps.backoffice.urls_game")),
    path("", include("apps.backoffice.urls_analytics")),
]
