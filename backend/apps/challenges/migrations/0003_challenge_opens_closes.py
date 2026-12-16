"""Iteration 4, step 1 of 3: add `opens_at` / `closes_at` (nullable) and let the old phase times go null."""

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("challenges", "0002_selection_starts_at"),
    ]

    operations = [
        migrations.RemoveConstraint(model_name="challenge", name="challenge_times_ordered"),
        migrations.RemoveConstraint(model_name="challenge", name="challenge_jury_size_positive"),
        migrations.AddField(model_name="challenge", name="opens_at", field=models.DateTimeField(null=True)),
        migrations.AddField(model_name="challenge", name="closes_at", field=models.DateTimeField(null=True)),
        migrations.AlterField(model_name="challenge", name="selection_starts_at", field=models.DateTimeField(null=True)),
        migrations.AlterField(model_name="challenge", name="selection_ends_at", field=models.DateTimeField(null=True)),
        migrations.AlterField(model_name="challenge", name="voting_ends_at", field=models.DateTimeField(null=True)),
    ]
