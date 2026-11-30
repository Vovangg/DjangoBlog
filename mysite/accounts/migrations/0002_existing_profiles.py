from django.conf import settings
from django.db import migrations


def create_existing_profiles(apps, schema_editor):
    User = apps.get_model(*settings.AUTH_USER_MODEL.split("."))
    Profile = apps.get_model("accounts", "Profile")
    database = schema_editor.connection.alias
    for user in User.objects.using(database).iterator():
        Profile.objects.using(database).get_or_create(user_id=user.pk)


class Migration(migrations.Migration):
    dependencies = [
        ("accounts", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(create_existing_profiles, migrations.RunPython.noop),
    ]
