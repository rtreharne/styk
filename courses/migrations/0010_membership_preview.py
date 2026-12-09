from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("courses", "0009_block_untitled"),
    ]

    operations = [
        migrations.AddField(
            model_name="membership",
            name="preview",
            field=models.BooleanField(default=False),
        ),
    ]
