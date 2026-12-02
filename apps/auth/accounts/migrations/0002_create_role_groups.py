from django.db import migrations


ROLE_GROUP_NAMES = (
    "PlatformAdmins",
    "Moderators",
    "RegisteredUsers",
    "ApprovedSellers",
)


def create_role_groups(apps, schema_editor):
    Group = apps.get_model("auth", "Group")
    groups = Group.objects.using(schema_editor.connection.alias)

    for name in ROLE_GROUP_NAMES:
        groups.get_or_create(name=name)


class Migration(migrations.Migration):
    dependencies = [
        ("accounts", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(create_role_groups, migrations.RunPython.noop),
    ]
