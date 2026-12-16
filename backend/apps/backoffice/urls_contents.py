from django.urls import path

from apps.backoffice.views.contents import (
    ContentCreateApi,
    ContentListApi,
    ContentRemoveAllApi,
    ContentRemoveApi,
    ContentUpdateApi,
)

urlpatterns = [
    path("contents/", ContentListApi.as_view(), name="content-list"),
    path("contents/create/", ContentCreateApi.as_view(), name="content-create"),
    path("contents/remove-all/", ContentRemoveAllApi.as_view(), name="content-remove-all"),
    path("contents/<int:content_id>/update/", ContentUpdateApi.as_view(), name="content-update"),
    path("contents/<int:content_id>/remove/", ContentRemoveApi.as_view(), name="content-remove"),
]
