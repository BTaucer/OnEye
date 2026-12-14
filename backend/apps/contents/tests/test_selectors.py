import pytest
from django.http import Http404

from apps.contents.selectors import content_get, content_list, content_list_with_usage, report_list
from apps.contents.services import content_create, content_remove, report_create
from apps.contents.tests.helpers import image_upload

pytestmark = pytest.mark.django_db


def test_players_do_not_see_removed_content_staff_do(player, staff):
    keep = content_create(user=staff, image=image_upload(), origin="ai")
    gone = content_create(user=staff, image=image_upload(), origin="real")
    content_remove(user=staff, content_id=gone.pk)
    assert list(content_list(user=player)) == [keep]
    assert set(content_list(user=staff, filters={"include_removed": True})) == {keep, gone}
    with pytest.raises(Http404):
        content_get(user=player, content_id=gone.pk)


def test_list_query_counts(player, staff, django_assert_num_queries):
    for _ in range(3):
        content = content_create(user=staff, image=image_upload(), origin="ai")
        report_create(user=player, content_id=content.pk, reason="x")
    with django_assert_num_queries(1):
        assert len(list(content_list_with_usage(user=staff))) == 3
    with django_assert_num_queries(1):
        assert [r.user.nickname and r.content.pk for r in report_list(user=staff)]


def test_reports_scoped_to_owner(player, make_user, staff):
    content = content_create(user=staff, image=image_upload(), origin="ai")
    report_create(user=player, content_id=content.pk, reason="x")
    assert report_list(user=make_user("x@example.com")).count() == 0
    assert report_list(user=player).count() == 1
