import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0011_split_modalities'),
    ]

    operations = [
        # O Django não troca a tabela intermediária de um campo: recria-o.
        migrations.RemoveField(model_name='teacherprofile', name='modalities'),
        migrations.AddField(
            model_name='teacherprofile',
            name='modalities',
            field=models.ManyToManyField(blank=True, related_name='teachers', through='accounts.TeacherModality', to='accounts.modality', verbose_name='modalidades'),
        ),
        migrations.AlterField(
            model_name='teacherstudent',
            name='service_mode',
            field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='teacher_student_links', to='accounts.servicemode', verbose_name='atendimento'),
        ),
    ]
