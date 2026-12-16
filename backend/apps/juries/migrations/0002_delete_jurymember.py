from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ("juries", "0001_initial"),
    ]

    operations = [
        migrations.DeleteModel(name="JuryMember"),
    ]
