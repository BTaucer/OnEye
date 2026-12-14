from django.urls import path

from apps.backoffice.views.users import UserBanApi, UserListApi, UserUnbanApi

urlpatterns = [
    path("users/", UserListApi.as_view(), name="user-list"),
    path("users/<int:user_id>/ban/", UserBanApi.as_view(), name="user-ban"),
    path("users/<int:user_id>/unban/", UserUnbanApi.as_view(), name="user-unban"),
]
