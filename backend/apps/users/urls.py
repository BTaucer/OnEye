from django.urls import path

from apps.users.views import UserConsentApi, UserDeleteApi, UserNicknameUpdateApi

app_name = "users"

urlpatterns = [
    path("me/consent/", UserConsentApi.as_view(), name="consent"),
    path("me/update/", UserNicknameUpdateApi.as_view(), name="update"),
    path("me/delete/", UserDeleteApi.as_view(), name="delete"),
]
