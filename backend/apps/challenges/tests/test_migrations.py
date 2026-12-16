"""Iteration 4 migrations keep production data: rounds in `selection` and `voting` with votes and submissions."""

from datetime import datetime, timezone as dt_timezone

import pytest
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

from apps.game.services import round_open
from apps.juries.selectors import jury_item_list, jury_progress_get
from apps.users.models import User

BEFORE = [("challenges", "0002_selection_starts_at"), ("contents", "0002_initial"), ("juries", "0001_initial")]


def utc(day: int, hour: int) -> datetime:
    return datetime(2026, 12, day, hour, tzinfo=dt_timezone.utc)


def _migrate(targets: list[tuple[str, str]] | None = None):
    executor = MigrationExecutor(connection)
    executor.migrate(targets or executor.loader.graph.leaf_nodes())
    executor = MigrationExecutor(connection)
    return executor.loader.project_state(targets or executor.loader.graph.leaf_nodes()).apps


@pytest.fixture
def old_schema(transactional_db):
    """The database as production has it today; always put back to the latest migrations afterwards."""
    yield _migrate(BEFORE)
    _migrate()


def test_rounds_in_selection_and_voting_survive(old_schema):
    apps = old_schema
    Content, Challenge = apps.get_model("contents", "Content"), apps.get_model("challenges", "Challenge")
    Submission = apps.get_model("challenges", "Submission")
    JuryItem, JuryMember, Vote = (apps.get_model("juries", n) for n in ("JuryItem", "JuryMember", "Vote"))
    u1 = User.objects.create_user(email="a@example.com", nickname="Igrac A")
    u2 = User.objects.create_user(email="b@example.com", nickname="Igrac B")

    ai = [Content.objects.create(image=f"contents/a{n}.webp", origin="ai") for n in range(3)]
    real = [Content.objects.create(image=f"contents/r{n}.webp", origin="real") for n in range(2)]
    spare = Content.objects.create(image="contents/spare.webp", origin="ai")

    def challenge(day: int, status: str, ai_ids, real_ids):
        row = Challenge.objects.create(
            date=utc(day, 0).date(), title=f"Dan {day}", status=status, jury_size=2,
            selection_starts_at=utc(day, 7), selection_ends_at=utc(day, 15), voting_ends_at=utc(day, 20),
        )
        row.ai_options.set(ai_ids)
        row.real_contents.set(real_ids)
        return row

    selecting = challenge(10, "selection", [c.id for c in ai], [c.id for c in real])
    Submission.objects.create(user_id=u1.id, challenge=selecting, content=ai[0])
    voting = challenge(11, "voting", [c.id for c in ai[:2]], [real[0].id])
    Submission.objects.create(user_id=u1.id, challenge=voting, content=ai[1])
    items = [
        JuryItem.objects.create(challenge=voting, content=content, position=position)
        for position, content in enumerate([ai[1], real[0]], start=1)
    ]
    JuryMember.objects.create(challenge=voting, user_id=u1.id)
    JuryMember.objects.create(challenge=voting, user_id=u2.id)
    Vote.objects.create(user_id=u1.id, item=items[1], decision="accept")
    Vote.objects.create(user_id=u2.id, item=items[0], decision="reject")
    revealed = challenge(9, "revealed", [ai[2].id], [real[1].id])

    apps = _migrate()
    Challenge, Content = apps.get_model("challenges", "Challenge"), apps.get_model("contents", "Content")
    rows = {c.id: c for c in Challenge.objects.all()}
    # rounds in selection / voting go back to draft (the scheduler re-opens them); revealed ones stay
    assert (rows[selecting.id].status, rows[voting.id].status, rows[revealed.id].status) == ("draft", "draft", "revealed")
    for old in (selecting, voting, revealed):
        assert rows[old.id].opens_at == old.selection_starts_at
        assert rows[old.id].closes_at == old.voting_ends_at
    assert {c.id: c.served for c in Content.objects.all()} == {
        **{c.id: True for c in [*ai, *real]},
        spare.id: False,
    }
    assert apps.get_model("challenges", "Submission").objects.count() == 2
    assert apps.get_model("juries", "Vote").objects.count() == 2
    assert apps.get_model("juries", "JuryItem").objects.count() == 2

    # the scheduler re-opens the voting round: only the missing items are added, votes stay
    round_open(user=None, challenge_id=voting.id)
    new_items = {i.content_id: i for i in jury_item_list(user=None, challenge_id=voting.id)}
    assert set(new_items) == {ai[0].id, ai[1].id, real[0].id}
    assert [new_items[ai[1].id].position, new_items[real[0].id].position] == [1, 2]
    assert new_items[ai[0].id].position == 3
    assert new_items[real[0].id].id == items[1].id
    assert jury_progress_get(user=u1, challenge_id=voting.id) == {"voted": 1, "total": 3, "done": False}
    assert jury_progress_get(user=u2, challenge_id=voting.id) == {"voted": 1, "total": 3, "done": False}

    # and the migration can be reversed: phase times come back from opens_at / closes_at
    apps = _migrate(BEFORE)
    old = {c.id: c for c in apps.get_model("challenges", "Challenge").objects.all()}
    assert old[voting.id].status == "selection"  # an open round goes back to the first phase
    assert old[selecting.id].status == "draft" and old[revealed.id].status == "revealed"  # never re-opened
    for row in old.values():
        assert row.selection_starts_at < row.selection_ends_at < row.voting_ends_at
    assert old[voting.id].selection_starts_at == utc(11, 7) and old[voting.id].voting_ends_at == utc(11, 20)
