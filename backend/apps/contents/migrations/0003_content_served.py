from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("contents", "0002_initial"),
    ]

    operations = [
        migrations.AddField(model_name="content", name="served", field=models.BooleanField(default=False)),
    ]
