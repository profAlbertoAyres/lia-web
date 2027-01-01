from django.apps import apps as global_apps
from django.contrib.auth.management import create_permissions
from django.db import migrations

# Estavam na lista de modalidades, mas são formas de atendimento.
SERVICE_MODES = ['Online', 'Presencial']
MODALITIES = [
    'Alongamento',
    'Corrida',
    'Emagrecimento',
    'Funcional',
    'Musculação',
    'Pilates',
]
CODENAMES = ['view_servicemode', 'add_servicemode', 'change_servicemode']


def split(apps, schema_editor):
    Modality = apps.get_model('accounts', 'Modality')
    ServiceMode = apps.get_model('accounts', 'ServiceMode')
    TeacherProfile = apps.get_model('accounts', 'TeacherProfile')
    TeacherModality = apps.get_model('accounts', 'TeacherModality')

    modes = {
        name: ServiceMode.objects.get_or_create(name=name)[0]
        for name in SERVICE_MODES
    }
    for teacher in TeacherProfile.objects.all():
        for modality in teacher.modalities.all():
            if modality.name in modes:
                teacher.service_modes.add(modes[modality.name])
            else:
                TeacherModality.objects.create(
                    teacher=teacher, modality=modality
                )
        teacher.modalities.clear()
    Modality.objects.filter(name__in=SERVICE_MODES).delete()
    for name in MODALITIES:
        Modality.objects.get_or_create(name=name)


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


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0010_service_mode'),
    ]

    operations = [
        migrations.RunPython(split),
        migrations.RunPython(add_permissions),
    ]
