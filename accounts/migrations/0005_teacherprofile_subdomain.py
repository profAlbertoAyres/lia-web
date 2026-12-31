import django.core.validators
from django.db import migrations, models
from django.utils.text import slugify

import core.subdomains


def suggest_subdomains(apps, schema_editor):
    """Dá um endereço, a partir do nome, a quem já estava cadastrado."""
    TeacherProfile = apps.get_model('accounts', 'TeacherProfile')
    used = set(core.subdomains.RESERVED_SUBDOMAINS)
    for teacher in TeacherProfile.objects.select_related('user').order_by('pk'):
        base = slugify(teacher.user.name).replace('-', '').replace('_', '')
        base = base[:50] or 'professor'
        subdomain, number = base, 2
        while subdomain in used:
            subdomain, number = f'{base}{number}', number + 1
        used.add(subdomain)
        teacher.subdomain = subdomain
        teacher.save(update_fields=['subdomain'])


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0004_platform_admin_permissions'),
    ]

    operations = [
        migrations.AddField(
            model_name='teacherprofile',
            name='subdomain',
            field=models.CharField(max_length=63, null=True),
        ),
        migrations.RunPython(suggest_subdomains, migrations.RunPython.noop),
        migrations.AlterField(
            model_name='teacherprofile',
            name='subdomain',
            field=models.CharField(error_messages={'unique': 'Este endereço já está em uso. Escolha outro.'}, max_length=63, unique=True, validators=[django.core.validators.RegexValidator('^[a-z0-9]([a-z0-9-]*[a-z0-9])?\\Z', 'Use só letras sem acento, números e hífen, sem hífen no início ou no fim.'), core.subdomains.validate_subdomain_available], verbose_name='endereço da página'),
        ),
    ]
