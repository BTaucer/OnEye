"""Iteration 4, step 2 of 3 (data only): keep production data.

`opens_at` = old `selection_starts_at`, `closes_at` = old `voting_ends_at`. Rounds in `selection` or `voting` become
`draft`, so the scheduler re-opens them (round_open adds only the missing jury items; votes and submissions stay).
Revealed rounds do not change. Kept in its own migration so Postgres has no pending trigger events when the next
migration alters the table.
"""

from django.db import migrations
from django.db.models import F


def forwards(apps, schema_editor):
    Challenge = apps.get_model("challenges", "Challenge")
    Challenge.objects.update(opens_at=F("selection_starts_at"), closes_at=F("voting_ends_at"))
    Challenge.objects.filter(status__in=["selection", "voting"]).update(status="draft")


def backwards(apps, schema_editor):
    """Old phase times from the new ones (selection ends halfway); an open round goes back to `selection`."""
    Challenge = apps.get_model("challenges", "Challenge")
    for challenge in Challenge.objects.all():  # layers: allow reverse data migration over a handful of rows
        challenge.selection_starts_at = challenge.opens_at
        challenge.voting_ends_at = challenge.closes_at
        challenge.selection_ends_at = challenge.opens_at + (challenge.closes_at - challenge.opens_at) / 2
        if challenge.status == "open":
            challenge.status = "selection"
        challenge.save(update_fields=["selection_starts_at", "selection_ends_at", "voting_ends_at", "status"])


class Migration(migrations.Migration):

    dependencies = [
        ("challenges", "0003_challenge_opens_closes"),
    ]

    operations = [
        migrations.RunPython(forwards, backwards),
    ]
