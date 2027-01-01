from django.apps import apps as global_apps
from django.contrib.auth.management import create_permissions
from django.db import migrations

CODENAMES = [
    'view_musclegroup',
    'add_musclegroup',
    'change_musclegroup',
    'view_exercise',
    'add_exercise',
    'change_exercise',
]


def get_permissions(apps):
    return apps.get_model('auth', 'Permission').objects.filter(
        content_type__app_label='workouts', codename__in=CODENAMES
    )


def add_permissions(apps, schema_editor):
    # Num banco novo, o Django só criaria as permissões ao fim do migrate.
    create_permissions(
        global_apps.get_app_config('workouts'), verbosity=0, apps=apps
    )
    group = apps.get_model('auth', 'Group').objects.get(name='platform_admin')
    group.permissions.add(*get_permissions(apps))


def remove_permissions(apps, schema_editor):
    group = apps.get_model('auth', 'Group').objects.get(name='platform_admin')
    group.permissions.remove(*get_permissions(apps))


class Migration(migrations.Migration):

    dependencies = [
        ('workouts', '0001_initial'),
        ('accounts', '0004_platform_admin_permissions'),
    ]

    operations = [
        migrations.RunPython(add_permissions, remove_permissions),
    ]
