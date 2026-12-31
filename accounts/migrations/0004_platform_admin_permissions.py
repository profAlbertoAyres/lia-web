from django.apps import apps as global_apps
from django.contrib.auth.management import create_permissions
from django.db import migrations

CODENAMES = [
    'view_teacherprofile',
    'change_teacherprofile',
    'view_modality',
    'add_modality',
    'change_modality',
]


def add_permissions(apps, schema_editor):
    # Num banco novo, o Django só criaria as permissões ao fim do migrate.
    create_permissions(
        global_apps.get_app_config('accounts'), verbosity=0, apps=apps
    )
    group = apps.get_model('auth', 'Group').objects.get(name='platform_admin')
    group.permissions.add(
        *apps.get_model('auth', 'Permission').objects.filter(
            content_type__app_label='accounts', codename__in=CODENAMES
        )
    )


def remove_permissions(apps, schema_editor):
    group = apps.get_model('auth', 'Group').objects.get(name='platform_admin')
    group.permissions.clear()


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0003_link_ended_status'),
    ]

    operations = [
        migrations.RunPython(add_permissions, remove_permissions),
    ]
