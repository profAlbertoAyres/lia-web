import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0009_teacher_email_confirmed_at'),
    ]

    operations = [
        migrations.CreateModel(
            name='ServiceMode',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('name', models.CharField(max_length=50, unique=True, verbose_name='nome')),
                ('is_active', models.BooleanField(default=True, verbose_name='ativa')),
            ],
            options={
                'verbose_name': 'forma de atendimento',
                'verbose_name_plural': 'formas de atendimento',
                'ordering': ['name'],
            },
        ),
        migrations.AddField(
            model_name='teacherprofile',
            name='service_modes',
            field=models.ManyToManyField(blank=True, related_name='teachers', to='accounts.servicemode', verbose_name='atendimento'),
        ),
        migrations.AddField(
            model_name='teacherstudent',
            name='service_mode',
            field=models.ForeignKey(null=True, on_delete=django.db.models.deletion.PROTECT, related_name='teacher_student_links', to='accounts.servicemode', verbose_name='atendimento'),
        ),
        migrations.CreateModel(
            name='TeacherModality',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('description', models.TextField(blank=True, verbose_name='descrição')),
                ('differential', models.TextField(blank=True, verbose_name='diferencial')),
                ('modality', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='teacher_modalities', to='accounts.modality', verbose_name='modalidade')),
                ('teacher', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='teacher_modalities', to='accounts.teacherprofile', verbose_name='professor')),
            ],
            options={
                'verbose_name': 'modalidade do professor',
                'verbose_name_plural': 'modalidades do professor',
                'ordering': ['modality__name'],
                'constraints': [
                    models.UniqueConstraint(fields=('teacher', 'modality'), name='unique_teacher_modality'),
                ],
            },
        ),
    ]
