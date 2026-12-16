"""Contents already in a challenge count as used in the current image cycle (data only)."""

from django.db import migrations


def forwards(apps, schema_editor):
    Content = apps.get_model("contents", "Content")
    Challenge = apps.get_model("challenges", "Challenge")
    used = [
        *Challenge.ai_options.through.objects.values_list("content_id", flat=True),
        *Challenge.real_contents.through.objects.values_list("content_id", flat=True),
    ]
    Content.objects.filter(id__in=set(used)).update(served=True)


class Migration(migrations.Migration):

    dependencies = [
        ("contents", "0003_content_served"),
        ("challenges", "0002_selection_starts_at"),
    ]

    operations = [
        migrations.RunPython(forwards, migrations.RunPython.noop),
    ]
