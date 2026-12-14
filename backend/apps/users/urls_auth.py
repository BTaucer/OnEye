from django.urls import path
from django.views.decorators.csrf import csrf_protect

from apps.users.views import (
    AuthConfigApi,
    AuthDevLoginApi,
    AuthGoogleApi,
    AuthLogoutApi,
    AuthMeApi,
)

app_name = "auth"


def csrf_enforced(view):
    """DRF views are csrf_exempt (and `wraps` copies that flag); turn the check back on."""
    protected = csrf_protect(view)
    protected.csrf_exempt = False
    return protected


# Login endpoints are anonymous, so DRF would skip CSRF for them; enforce it explicitly.
urlpatterns = [
    path("config/", AuthConfigApi.as_view(), name="config"),
    path("google/", csrf_enforced(AuthGoogleApi.as_view()), name="google"),
    path("dev-login/", csrf_enforced(AuthDevLoginApi.as_view()), name="dev-login"),
    path("logout/", AuthLogoutApi.as_view(), name="logout"),
    path("me/", AuthMeApi.as_view(), name="me"),
]
