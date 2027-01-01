import datetime

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import F, Q
from django.utils import timezone

from accounts.models import LinkStatus, TeacherProfile, TeacherStudent
from core.querysets import TenantQuerySet

MINUTES_VALIDATORS = [MinValueValidator(15), MaxValueValidator(240)]


class Weekday(models.IntegerChoices):
    """Mesma numeração de `date.weekday()`."""

    MONDAY = 0, 'Segunda-feira'
    TUESDAY = 1, 'Terça-feira'
    WEDNESDAY = 2, 'Quarta-feira'
    THURSDAY = 3, 'Quinta-feira'
    FRIDAY = 4, 'Sexta-feira'
    SATURDAY = 5, 'Sábado'
    SUNDAY = 6, 'Domingo'


class ScheduleSettings(models.Model):
    """Regras da agenda de cada professor."""

    teacher = models.OneToOneField(
        TeacherProfile,
        on_delete=models.CASCADE,
        related_name='schedule_settings',
        verbose_name='professor',
    )
    lesson_minutes = models.PositiveSmallIntegerField(
        'duração da aula (minutos)',
        default=60,
        validators=MINUTES_VALIDATORS,
    )
    capacity = models.PositiveSmallIntegerField(
        'alunos no mesmo horário',
        default=1,
        validators=[MinValueValidator(1), MaxValueValidator(50)],
    )
    cancel_hours = models.PositiveSmallIntegerField(
        'prazo para o aluno cancelar (horas antes)',
        default=24,
        validators=[MaxValueValidator(168)],
    )

    class Meta:
        verbose_name = 'regras da agenda'
        verbose_name_plural = 'regras das agendas'


class StudentDuration(models.Model):
    """Duração própria de um aluno, diferente do padrão do professor."""

    link = models.OneToOneField(
        TeacherStudent,
        on_delete=models.CASCADE,
        related_name='duration',
        verbose_name='aluno',
    )
    lesson_minutes = models.PositiveSmallIntegerField(
        'duração da aula (minutos)', validators=MINUTES_VALIDATORS
    )

    class Meta:
        verbose_name = 'duração do aluno'
        verbose_name_plural = 'durações dos alunos'


class WorkingHours(models.Model):
    """Período da semana padrão em que o professor atende."""

    teacher = models.ForeignKey(
        TeacherProfile,
        on_delete=models.CASCADE,
        related_name='working_hours',
        verbose_name='professor',
    )
    weekday = models.PositiveSmallIntegerField('dia', choices=Weekday)
    start_time = models.TimeField('das')
    end_time = models.TimeField('até')

    class Meta:
        verbose_name = 'horário de atendimento'
        verbose_name_plural = 'horários de atendimento'
        ordering = ['weekday', 'start_time']
        constraints = [
            models.CheckConstraint(
                condition=Q(end_time__gt=F('start_time')),
                name='working_hours_end_after_start',
                violation_error_message='O fim deve ser depois do início.',
            ),
        ]


class TimeOff(models.Model):
    """Dias sem atendimento: folga, feriado ou viagem."""

    teacher = models.ForeignKey(
        TeacherProfile,
        on_delete=models.CASCADE,
        related_name='time_off',
        verbose_name='professor',
    )
    start_date = models.DateField('primeiro dia')
    end_date = models.DateField('último dia')
    reason = models.CharField('motivo', max_length=100, blank=True)

    class Meta:
        verbose_name = 'dias sem atendimento'
        verbose_name_plural = 'dias sem atendimento'
        ordering = ['start_date']
        constraints = [
            models.CheckConstraint(
                condition=Q(end_date__gte=F('start_date')),
                name='time_off_end_after_start',
                violation_error_message=(
                    'O último dia não pode ser antes do primeiro.'
                ),
            ),
        ]


class LinkedQuerySet(TenantQuerySet):
    def for_teacher(self, teacher):
        """Só alunos com vínculo ativo."""
        return super().for_teacher(teacher).filter(
            link__status=LinkStatus.APPROVED
        )


class RequestStatus(models.TextChoices):
    REQUESTED = 'requested', 'Aguardando resposta'
    ACTIVE = 'active', 'Ativo'
    REJECTED = 'rejected', 'Recusado'
    ENDED = 'ended', 'Encerrado'


class FixedLesson(models.Model):
    """Horário fixo semanal. Vale até o professor encerrar."""

    link = models.ForeignKey(
        TeacherStudent,
        on_delete=models.PROTECT,
        related_name='fixed_lessons',
        verbose_name='aluno',
    )
    weekday = models.PositiveSmallIntegerField('dia', choices=Weekday)
    start_time = models.TimeField('horário')
    minutes = models.PositiveSmallIntegerField('duração (minutos)')
    start_date = models.DateField('a partir de')
    status = models.CharField(
        'situação',
        max_length=10,
        choices=RequestStatus,
        default=RequestStatus.ACTIVE,
    )
    # Até que dia as aulas deste horário já foram criadas.
    generated_until = models.DateField('criadas até', null=True, blank=True)

    objects = LinkedQuerySet.as_manager()

    class Meta:
        verbose_name = 'horário fixo'
        verbose_name_plural = 'horários fixos'
        ordering = ['weekday', 'start_time']

    def __str__(self):
        return f'{self.get_weekday_display()}, {self.start_time:%H:%M}'


class LessonStatus(models.TextChoices):
    REQUESTED = 'requested', 'Aguardando resposta'
    CONFIRMED = 'confirmed', 'Confirmada'
    REJECTED = 'rejected', 'Recusada'
    CANCELLED = 'cancelled', 'Cancelada'
    MISSED = 'missed', 'Falta do aluno'


class LessonQuerySet(LinkedQuerySet):
    def busy(self):
        """Ocupam lugar na agenda."""
        return self.filter(
            status__in=[LessonStatus.REQUESTED, LessonStatus.CONFIRMED]
        )

    def charged(self):
        """Contam no pacote e na cobrança por aula atendida."""
        return self.filter(
            Q(status__in=[LessonStatus.CONFIRMED, LessonStatus.MISSED])
            | Q(status=LessonStatus.CANCELLED, is_charged=True)
        )

    def upcoming(self):
        return self.filter(ends_at__gt=timezone.now())

    def on_date(self, date):
        return self.filter(starts_at__date=date)


class Lesson(models.Model):
    """Aula. A confirmada que já passou conta como feita."""

    link = models.ForeignKey(
        TeacherStudent,
        on_delete=models.PROTECT,
        related_name='lessons',
        verbose_name='aluno',
    )
    starts_at = models.DateTimeField('início')
    ends_at = models.DateTimeField('fim')
    status = models.CharField(
        'situação',
        max_length=10,
        choices=LessonStatus,
        default=LessonStatus.CONFIRMED,
    )
    fixed_lesson = models.ForeignKey(
        FixedLesson,
        on_delete=models.PROTECT,
        related_name='lessons',
        verbose_name='horário fixo',
        null=True,
        blank=True,
    )
    # O dia previsto no horário fixo, para a aula não ser criada de novo.
    fixed_date = models.DateField('dia do horário fixo', null=True, blank=True)
    # Troca de horário: ao confirmar esta aula, a outra é cancelada.
    replaces = models.ForeignKey(
        'self',
        on_delete=models.SET_NULL,
        related_name='replacements',
        verbose_name='no lugar de',
        null=True,
        blank=True,
    )
    is_charged = models.BooleanField('cancelada fora do prazo', default=False)
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='changed_lessons',
        verbose_name='alterada por',
        null=True,
        blank=True,
    )
    changed_at = models.DateTimeField('alterada em', auto_now=True)

    objects = LessonQuerySet.as_manager()

    class Meta:
        verbose_name = 'aula'
        verbose_name_plural = 'aulas'
        ordering = ['starts_at', 'pk']
        constraints = [
            models.UniqueConstraint(
                fields=['fixed_lesson', 'fixed_date'],
                name='unique_fixed_lesson_date',
            ),
            models.CheckConstraint(
                condition=Q(ends_at__gt=F('starts_at')),
                name='lesson_end_after_start',
            ),
        ]

    def __str__(self):
        return f'{self.link.student} em {self.when}'

    @property
    def when(self):
        return f'{timezone.localtime(self.starts_at):%d/%m/%Y às %H:%M}'

    @property
    def is_past(self):
        return self.ends_at <= timezone.now()

    @property
    def status_label(self):
        if self.status == LessonStatus.CONFIRMED and self.is_past:
            return 'Feita'
        if self.status == LessonStatus.CANCELLED and self.is_charged:
            return 'Cancelada fora do prazo'
        return self.get_status_display()

    @property
    def cancel_deadline(self):
        hours = get_settings(self.link.teacher).cancel_hours
        return self.starts_at - datetime.timedelta(hours=hours)

    @property
    def can_student_change(self):
        """Pedido sem resposta pode ser desfeito até a hora da aula."""
        if self.status == LessonStatus.REQUESTED:
            return self.starts_at > timezone.now()
        return (
            self.status == LessonStatus.CONFIRMED
            and timezone.now() <= self.cancel_deadline
        )


def get_settings(teacher):
    """Regras do professor; sem cadastro, valem os padrões."""
    try:
        return teacher.schedule_settings
    except ScheduleSettings.DoesNotExist:
        return ScheduleSettings(teacher=teacher)


def get_lesson_minutes(link):
    try:
        return link.duration.lesson_minutes
    except StudentDuration.DoesNotExist:
        return get_settings(link.teacher).lesson_minutes
