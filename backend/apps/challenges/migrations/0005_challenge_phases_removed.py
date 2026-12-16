"""Iteration 4, step 3 of 3: drop the phase fields and `jury_size`, make `opens_at` / `closes_at` required."""

from django.db import migrations, models
from django.db.models import F, Q


class Migration(migrations.Migration):

    dependencies = [
        ("challenges", "0004_challenge_times_data"),
    ]

    operations = [
        migrations.RemoveField(model_name="challenge", name="selection_starts_at"),
        migrations.RemoveField(model_name="challenge", name="selection_ends_at"),
        migrations.RemoveField(model_name="challenge", name="voting_ends_at"),
        migrations.RemoveField(model_name="challenge", name="jury_size"),
        migrations.AlterField(model_name="challenge", name="opens_at", field=models.DateTimeField()),
        migrations.AlterField(model_name="challenge", name="closes_at", field=models.DateTimeField()),
        migrations.AlterField(
            model_name="challenge",
            name="status",
            field=models.CharField(
                choices=[("draft", "Draft"), ("open", "Open"), ("revealed", "Revealed")],
                db_index=True,
                default="draft",
                max_length=10,
            ),
        ),
        migrations.AddConstraint(
            model_name="challenge",
            constraint=models.CheckConstraint(condition=Q(opens_at__lt=F("closes_at")), name="challenge_opens_before_closes"),
        ),
    ]
