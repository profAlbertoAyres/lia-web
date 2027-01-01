from django.core.exceptions import ValidationError
from django.db import migrations


def unmask(apps, schema_editor):
    """Tira a máscara do que já foi gravado.

    Valor incompleto fica como está, para ser corrigido na próxima edição.
    """
    for model_name, field_name in [
        ('User', 'phone'),
        ('TeacherProfile', 'cref'),
    ]:
        model = apps.get_model('accounts', model_name)
        field = model._meta.get_field(field_name)
        for item in model._base_manager.all():
            old = getattr(item, field_name)
            try:
                new = field.clean(old, item)
            except ValidationError:
                continue
            if new != old:
                setattr(item, field_name, new)
                item.save(update_fields=[field_name])


class Migration(migrations.Migration):
    dependencies = [('accounts', '0007_phone_and_cref_fields')]

    operations = [migrations.RunPython(unmask, migrations.RunPython.noop)]
