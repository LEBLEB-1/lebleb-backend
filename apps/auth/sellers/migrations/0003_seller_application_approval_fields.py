import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


SELLER_PERMISSIONS = (
    ("review_seller_application", "Can review seller applications"),
    ("approve_seller", "Can approve seller applications"),
    ("reject_seller", "Can reject seller applications"),
    ("view_seller_applications", "Can view all seller applications"),
)


def grant_platform_admin_permissions(apps, schema_editor):
    database = schema_editor.connection.alias
    Group = apps.get_model("auth", "Group")
    Permission = apps.get_model("auth", "Permission")
    ContentType = apps.get_model("contenttypes", "ContentType")

    group = Group.objects.using(database).filter(name="PlatformAdmins").first()
    if group is None:
        return

    content_type, _ = ContentType.objects.using(database).get_or_create(
        app_label="sellers",
        model="sellerapplication",
    )
    permissions = []
    for codename, name in SELLER_PERMISSIONS:
        permission, _ = Permission.objects.using(database).get_or_create(
            content_type=content_type,
            codename=codename,
            defaults={"name": name},
        )
        permissions.append(permission)
    group.permissions.add(*permissions)


def preserve_existing_seller_profiles(apps, schema_editor):
    SellerProfile = apps.get_model("sellers", "SellerProfile")
    SellerProfile.objects.using(schema_editor.connection.alias).update(
        approval_status="approved"
    )


class Migration(migrations.Migration):
    dependencies = [
        ("accounts", "0002_create_role_groups"),
        ("locations", "0001_initial"),
        ("sellers", "0002_sellerapplication_one_pending_seller_application"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name="sellerapplication",
            name="one_pending_seller_application",
        ),
        migrations.RenameField(
            model_name="sellerapplication",
            old_name="applicant",
            new_name="user",
        ),
        migrations.RenameField(
            model_name="sellerapplication",
            old_name="display_name",
            new_name="proposed_display_name",
        ),
        migrations.RenameField(
            model_name="sellerapplication",
            old_name="public_phone",
            new_name="contact_phone",
        ),
        migrations.RenameField(
            model_name="sellerapplication",
            old_name="submitted_at",
            new_name="created_at",
        ),
        migrations.RenameField(
            model_name="sellerapplication",
            old_name="review_note",
            new_name="review_notes",
        ),
        migrations.AlterField(
            model_name="sellerapplication",
            name="seller_type",
            field=models.CharField(
                choices=[("individual", "Individual"), ("business", "Business")],
                max_length=20,
            ),
        ),
        migrations.AddField(
            model_name="sellerapplication",
            name="description",
            field=models.TextField(blank=True),
        ),
        migrations.AddField(
            model_name="sellerapplication",
            name="area",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="seller_applications",
                to="locations.area",
            ),
        ),
        migrations.AddField(
            model_name="sellerapplication",
            name="updated_at",
            field=models.DateTimeField(auto_now=True),
        ),
        migrations.AddField(
            model_name="sellerapplication",
            name="rejection_reason",
            field=models.TextField(blank=True),
        ),
        migrations.AlterModelOptions(
            name="sellerapplication",
            options={
                "ordering": ["-created_at"],
                "permissions": list(SELLER_PERMISSIONS),
            },
        ),
        migrations.AddConstraint(
            model_name="sellerapplication",
            constraint=models.UniqueConstraint(
                condition=models.Q(("status", "pending")),
                fields=("user",),
                name="one_pending_seller_application",
            ),
        ),
        migrations.AddField(
            model_name="sellerprofile",
            name="description",
            field=models.TextField(blank=True),
        ),
        migrations.AddField(
            model_name="sellerprofile",
            name="area",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="seller_profiles",
                to="locations.area",
            ),
        ),
        migrations.AddField(
            model_name="sellerprofile",
            name="approval_status",
            field=models.CharField(
                choices=[
                    ("approved", "Approved"),
                    ("suspended", "Suspended"),
                    ("revoked", "Revoked"),
                ],
                default="suspended",
                max_length=20,
            ),
        ),
        migrations.RunPython(
            preserve_existing_seller_profiles,
            migrations.RunPython.noop,
        ),
        migrations.AlterField(
            model_name="sellerprofile",
            name="seller_type",
            field=models.CharField(
                choices=[("individual", "Individual"), ("business", "Business")],
                max_length=20,
            ),
        ),
        migrations.RunPython(
            grant_platform_admin_permissions,
            migrations.RunPython.noop,
        ),
    ]
