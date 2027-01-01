from django.apps import apps as global_apps
from django.contrib.auth.management import create_permissions
from django.db import migrations

CODENAMES = ['view_gym', 'add_gym', 'change_gym']


def add_permissions(apps, schema_editor):
    # Num banco novo, o Django só criaria as permissões ao fim do migrate.
    create_permissions(
        global_apps.get_app_config('gyms'), verbosity=0, apps=apps
    )
    group = apps.get_model('auth', 'Group').objects.get(name='platform_admin')
    group.permissions.add(
        *apps.get_model('auth', 'Permission').objects.filter(
            content_type__app_label='gyms', codename__in=CODENAMES
        )
    )


class Migration(migrations.Migration):

    dependencies = [
        ('gyms', '0001_initial'),
        ('accounts', '0011_split_modalities'),
    ]

    operations = [
        migrations.RunPython(add_permissions, migrations.RunPython.noop),
    ]
