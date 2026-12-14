import random

from django.db import migrations

LOW, HIGH = 10000, 99999


def assign_player_nicknames(apps, schema_editor):
    User = apps.get_model("users", "User")
    user_ids = list(User.objects.order_by("pk").values_list("pk", flat=True))
    if not user_ids:
        return
    if len(user_ids) > HIGH - LOW + 1:
        raise RuntimeError("More users than available Player NNNNN nicknames.")
    # Sample distinct numbers up front: unique among themselves, no retry loop.
    numbers = random.SystemRandom().sample(range(LOW, HIGH + 1), len(user_ids))
    # Two passes so the unique constraint never trips on an old nickname that
    # happens to equal a new one (an old "Player 12345" belonging to another row).
    for user_id in user_ids:
        User.objects.filter(pk=user_id).update(nickname=f"tmp-{user_id}")
    for user_id, number in zip(user_ids, numbers):
        User.objects.filter(pk=user_id).update(nickname=f"Player {number}")


class Migration(migrations.Migration):
    dependencies = [("users", "0002_nickname_allow_spaces")]

    operations = [migrations.RunPython(assign_player_nicknames, migrations.RunPython.noop)]
