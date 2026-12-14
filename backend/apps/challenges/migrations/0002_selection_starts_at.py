from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.db import migrations, models
from django.db.models import F, Q

ZAGREB = ZoneInfo("Europe/Zagreb")


def starts_fill(apps, schema_editor):
    """`date` 08:00 Europe/Zagreb, or one hour before selection_ends_at when that would break the ordering."""
    Challenge = apps.get_model("challenges", "Challenge")
    for challenge in Challenge.objects.all():  # layers: allow data migration over a handful of rows
        starts = datetime.combine(challenge.date, time(8, 0), tzinfo=ZAGREB)
        if starts >= challenge.selection_ends_at:
            starts = challenge.selection_ends_at - timedelta(hours=1)
        challenge.selection_starts_at = starts
        challenge.save(update_fields=["selection_starts_at"])


class Migration(migrations.Migration):

    dependencies = [
        ("challenges", "0001_initial"),
    ]

    operations = [
        migrations.RemoveConstraint(model_name="challenge", name="challenge_selection_before_voting_end"),
        migrations.RemoveConstraint(model_name="challenge", name="challenge_jury_size_positive"),
        migrations.AddField(
            model_name="challenge",
            name="selection_starts_at",
            field=models.DateTimeField(null=True),
        ),
        migrations.RunPython(starts_fill, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="challenge",
            name="selection_starts_at",
            field=models.DateTimeField(),
        ),
        migrations.AlterField(
            model_name="challenge",
            name="jury_size",
            field=models.PositiveIntegerField(blank=True, null=True),
        ),
        migrations.AddConstraint(
            model_name="challenge",
            constraint=models.CheckConstraint(
                condition=Q(selection_starts_at__lt=F("selection_ends_at")) & Q(selection_ends_at__lt=F("voting_ends_at")),
                name="challenge_times_ordered",
            ),
        ),
        migrations.AddConstraint(
            model_name="challenge",
            constraint=models.CheckConstraint(
                condition=Q(jury_size__isnull=True) | Q(jury_size__gte=1), name="challenge_jury_size_positive"
            ),
        ),
    ]
