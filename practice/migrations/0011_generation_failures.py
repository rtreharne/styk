from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("practice", "0010_sprintstock"),
    ]

    operations = [
        migrations.AddField(
            model_name="generation",
            name="failures",
            field=models.PositiveSmallIntegerField(default=0),
        ),
    ]
