from itertools import groupby

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import F, Q
from django.utils import timezone
from django.utils.translation import gettext, ngettext
from django.utils.translation import gettext_lazy as _

from accounts.models import StudentProfile, TeacherProfile, TeacherStudent

from .querysets import (
    ExerciseQuerySet,
    WorkoutQuerySet,
    WorkoutSessionQuerySet,
)
from .validators import validate_youtube_url


class MuscleGroup(models.Model):
    name = models.CharField(_('nome'), max_length=60, unique=True)
    is_active = models.BooleanField(_('ativo'), default=True)

    class Meta:
        verbose_name = _('grupo muscular')
        verbose_name_plural = _('grupos musculares')
        ordering = ['name']

    def __str__(self):
        return self.name


class Measure(models.TextChoices):
    REPS = 'reps', _('Repetições')
    TIME = 'time', _('Tempo (segundos)')
    DISTANCE = 'distance', _('Distância (metros)')


def describe_sets(measure, sets):
    """Resumo das séries: uma linha se iguais ou uma linha por série.

    `sets` traz, para o número de cada série, a lista das etapas
    (quantidade, carga).
    """
    texts = {
        number: ' + '.join(describe_stage(measure, *stage) for stage in stages)
        for number, stages in sets.items()
    }
    if len(texts) > 1 and len(set(texts.values())) == 1:
        return [
            gettext('%(count)s séries: %(text)s')
            % {'count': len(texts), 'text': next(iter(texts.values()))}
        ]
    return [
        gettext('Série %(number)s: %(text)s')
        % {'number': number, 'text': text}
        for number, text in texts.items()
    ]


def describe_stage(measure, amount, load):
    units = {
        Measure.REPS: ngettext('repetição', 'repetições', amount),
        Measure.TIME: 's',
        Measure.DISTANCE: 'm',
    }
    text = f'{amount} {units[measure]}'
    if load is None:
        return text
    load = f'{load:.2f}'.rstrip('0').rstrip('.').replace('.', ',')
    return gettext('%(text)s com %(load)s kg') % {'text': text, 'load': load}


class Exercise(models.Model):
    """Exercício da biblioteca comum (sem professor) ou de um professor."""

    teacher = models.ForeignKey(
        TeacherProfile,
        on_delete=models.PROTECT,
        related_name='exercises',
        verbose_name=_('professor'),
        null=True,
        blank=True,
    )
    muscle_group = models.ForeignKey(
        MuscleGroup,
        on_delete=models.PROTECT,
        related_name='exercises',
        verbose_name=_('grupo muscular'),
    )
    name = models.CharField(_('nome'), max_length=100)
    instructions = models.TextField(_('instruções'), blank=True)
    video_url = models.URLField(
        _('link do YouTube'),
        blank=True,
        validators=[validate_youtube_url],
    )
    measure = models.CharField(
        _('medido por'),
        max_length=10,
        choices=Measure,
        default=Measure.REPS,
    )
    is_active = models.BooleanField(_('ativo'), default=True)

    objects = ExerciseQuerySet.as_manager()

    class Meta:
        verbose_name = _('exercício')
        verbose_name_plural = _('exercícios')
        ordering = ['name']

    def __str__(self):
        return self.name

    def as_option(self):
        """Opção da janela de pesquisa (core/pickers.py)."""
        detail = str(self.muscle_group)
        if self.teacher_id:
            detail = gettext('%(group)s, exercício seu') % {'group': detail}
        return {
            'pk': self.pk,
            'name': self.name,
            'detail': detail,
            'kind': self.measure,
            'kind_label': self.get_measure_display(),
        }

    def clean(self):
        # Trocar a medida mudaria o sentido das séries já montadas:
        # 12 repetições virariam 12 segundos.
        if (
            self.pk
            and self.sheet_exercises.exists()
            and Exercise.objects.filter(pk=self.pk)
            .exclude(measure=self.measure)
            .exists()
        ):
            raise ValidationError({
                'measure': gettext(
                    'Este exercício já está em um treino. '
                    'Para medir de outra forma, cadastre outro exercício.'
                ),
            })


class Workout(models.Model):
    """Treino montado pelo professor ou pelo próprio aluno.

    O do professor é de um aluno ou, sem vínculo e sem datas, modelo pronto.
    O próprio só tem o aluno e a data em que foi montado.
    """

    teacher = models.ForeignKey(
        TeacherProfile,
        on_delete=models.PROTECT,
        related_name='workouts',
        verbose_name=_('professor'),
        null=True,
        blank=True,
    )
    student = models.ForeignKey(
        StudentProfile,
        on_delete=models.PROTECT,
        related_name='own_workouts',
        verbose_name=_('aluno que montou'),
        null=True,
        blank=True,
    )
    link = models.ForeignKey(
        TeacherStudent,
        on_delete=models.PROTECT,
        related_name='workouts',
        verbose_name=_('aluno'),
        null=True,
        blank=True,
    )
    name = models.CharField(_('nome'), max_length=100)
    start_date = models.DateField(_('início'), null=True, blank=True)
    end_date = models.DateField(_('fim'), null=True, blank=True)

    objects = WorkoutQuerySet.as_manager()

    class Meta:
        verbose_name = _('treino')
        verbose_name_plural = _('treinos')
        constraints = [
            models.CheckConstraint(
                condition=Q(
                    teacher__isnull=False,
                    student__isnull=True,
                    link__isnull=True,
                    start_date__isnull=True,
                    end_date__isnull=True,
                )
                | Q(
                    teacher__isnull=False,
                    student__isnull=True,
                    link__isnull=False,
                    start_date__isnull=False,
                    end_date__isnull=False,
                )
                | Q(
                    teacher__isnull=True,
                    student__isnull=False,
                    link__isnull=True,
                    start_date__isnull=False,
                    end_date__isnull=True,
                ),
                name='workout_single_owner_and_dates',
                violation_error_message=_(
                    'Informe o início e o fim do treino do aluno. '
                    'O modelo pronto não tem datas.'
                ),
            ),
            models.CheckConstraint(
                condition=Q(end_date__isnull=True)
                | Q(end_date__gte=F('start_date')),
                name='workout_end_after_start',
                violation_error_message=_(
                    'O fim não pode ser antes do início.'
                ),
            ),
        ]

    def __str__(self):
        return self.name

    def as_option(self):
        """Opção da janela de pesquisa (core/pickers.py)."""
        return {
            'pk': self.pk,
            'name': self.name,
            'detail': str(self.link.student) if self.link_id else gettext('Modelo'),
        }

    def clean(self):
        if self.link_id is None:
            return
        if self.link.teacher_id != self.teacher_id:
            raise ValidationError(gettext('Este aluno não é deste professor.'))
        if self.start_date and self.end_date and (
            Workout.objects.filter(
                link=self.link_id,
                start_date__lte=self.end_date,
                end_date__gte=self.start_date,
            )
            .exclude(pk=self.pk)
            .exists()
        ):
            raise ValidationError(
                gettext('O aluno já tem outro treino neste período.'),
            )

    @property
    def is_template(self):
        return self.link_id is None and self.student_id is None

    @property
    def is_expired(self):
        return (
            self.end_date is not None
            and self.end_date < timezone.localdate()
        )

    @property
    def is_scheduled(self):
        return (
            self.start_date is not None
            and self.start_date > timezone.localdate()
        )


class WorkoutSheet(models.Model):
    """Ficha do treino, como A, B ou C."""

    workout = models.ForeignKey(
        Workout,
        on_delete=models.CASCADE,
        related_name='sheets',
        verbose_name=_('treino'),
    )
    name = models.CharField(_('nome'), max_length=60)
    order = models.PositiveSmallIntegerField(_('ordem'))

    class Meta:
        verbose_name = _('ficha')
        verbose_name_plural = _('fichas')
        ordering = ['order', 'pk']

    def __str__(self):
        return self.name


class SheetExercise(models.Model):
    sheet = models.ForeignKey(
        WorkoutSheet,
        on_delete=models.CASCADE,
        related_name='sheet_exercises',
        verbose_name=_('ficha'),
    )
    exercise = models.ForeignKey(
        Exercise,
        on_delete=models.PROTECT,
        related_name='sheet_exercises',
        verbose_name=_('exercício'),
    )
    order = models.PositiveSmallIntegerField(_('ordem'))
    # Mesmo número na mesma ficha: feitos em sequência (bi-set, circuito).
    group = models.PositiveSmallIntegerField(_('grupo'), null=True, blank=True)
    rest_seconds = models.PositiveSmallIntegerField(
        _('descanso entre as séries (segundos)'),
        default=60,
        validators=[MinValueValidator(1)],
    )
    transition_seconds = models.PositiveSmallIntegerField(
        _('descanso até o próximo exercício (segundos)'),
        default=120,
        validators=[MinValueValidator(1)],
    )
    notes = models.TextField(_('observação'), blank=True)

    class Meta:
        verbose_name = _('exercício da ficha')
        verbose_name_plural = _('exercícios da ficha')
        ordering = ['order', 'pk']

    def __str__(self):
        return f'{self.sheet} / {self.exercise}'

    def clean(self):
        if self.exercise_id is None or self.sheet_id is None:
            return
        owner_id = self.exercise.teacher_id
        if owner_id not in (None, self.sheet.workout.teacher_id):
            raise ValidationError({
                'exercise': gettext('Este exercício não está disponível.'),
            })

    def get_sets(self):
        """Séries planejadas; cada uma é a lista das etapas (meta, carga)."""
        return [
            [(stage.target, stage.load) for stage in stages]
            for _, stages in groupby(
                self.prescribed_sets.all(), key=lambda item: item.set_number
            )
        ]

    def describe_sets(self):
        return describe_sets(
            self.exercise.measure, dict(enumerate(self.get_sets(), 1))
        )


class PrescribedSet(models.Model):
    """Etapa de uma série planejada.

    A série comum tem uma etapa. No drop-set, a mesma série tem várias, com
    troca de carga e sem descanso entre elas.
    """

    sheet_exercise = models.ForeignKey(
        SheetExercise,
        on_delete=models.CASCADE,
        related_name='prescribed_sets',
        verbose_name=_('exercício da ficha'),
    )
    set_number = models.PositiveSmallIntegerField(_('série'))
    stage = models.PositiveSmallIntegerField(_('etapa'), default=1)
    # Repetições, segundos ou metros, conforme a medida do exercício.
    target = models.PositiveIntegerField(_('meta'))
    load = models.DecimalField(
        _('carga sugerida (kg)'),
        max_digits=6,
        decimal_places=2,
        null=True,
        blank=True,
    )

    class Meta:
        verbose_name = _('série planejada')
        verbose_name_plural = _('séries planejadas')
        ordering = ['set_number', 'stage']
        constraints = [
            models.UniqueConstraint(
                fields=['sheet_exercise', 'set_number', 'stage'],
                name='unique_prescribed_set_stage',
                violation_error_message=_('Esta etapa da série já existe.'),
            ),
            models.CheckConstraint(
                condition=Q(set_number__gte=1, stage__gte=1, target__gte=1),
                name='prescribed_set_positive_numbers',
                violation_error_message=_(
                    'Série, etapa e meta devem ser maiores que zero.'
                ),
            ),
            models.CheckConstraint(
                condition=Q(load__isnull=True) | Q(load__gte=0),
                name='prescribed_set_load_not_negative',
                violation_error_message=_('A carga não pode ser negativa.'),
            ),
        ]

    def __str__(self):
        return (
            gettext('Série %(set_number)s, etapa %(stage)s')
            % {'set_number': self.set_number, 'stage': self.stage}
        )


class WorkoutSession(models.Model):
    """Treino realizado.

    Guarda cópia dos nomes: o histórico não muda se o professor alterar ou
    apagar o treino.
    """

    link = models.ForeignKey(
        TeacherStudent,
        on_delete=models.PROTECT,
        related_name='workout_sessions',
        verbose_name=_('aluno'),
        null=True,
        blank=True,
    )
    # Só no treino que o próprio aluno montou.
    student = models.ForeignKey(
        StudentProfile,
        on_delete=models.PROTECT,
        related_name='own_workout_sessions',
        verbose_name=_('aluno que montou'),
        null=True,
        blank=True,
    )
    sheet = models.ForeignKey(
        WorkoutSheet,
        on_delete=models.SET_NULL,
        related_name='sessions',
        verbose_name=_('ficha'),
        null=True,
    )
    workout_name = models.CharField(_('nome do treino'), max_length=100)
    sheet_name = models.CharField(_('nome da ficha'), max_length=60)
    started_at = models.DateTimeField(_('início'), default=timezone.now)
    finished_at = models.DateTimeField(_('término'), null=True, blank=True)
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='recorded_workout_sessions',
        verbose_name=_('anotado por'),
    )

    objects = WorkoutSessionQuerySet.as_manager()

    class Meta:
        verbose_name = _('treino realizado')
        verbose_name_plural = _('treinos realizados')
        ordering = ['-started_at']
        constraints = [
            models.CheckConstraint(
                condition=Q(link__isnull=False, student__isnull=True)
                | Q(link__isnull=True, student__isnull=False),
                name='workout_session_single_owner',
            ),
            models.CheckConstraint(
                condition=Q(finished_at__isnull=True)
                | Q(finished_at__gte=F('started_at')),
                name='workout_session_finish_after_start',
                violation_error_message=_(
                    'O término não pode ser antes do início.'
                ),
            ),
        ]

    def __str__(self):
        return f'{self.workout_name} / {self.sheet_name}'

    def clean(self):
        if self.sheet_id and (
            self.sheet.workout.link_id != self.link_id
            or self.sheet.workout.student_id != self.student_id
        ):
            raise ValidationError(gettext('Esta ficha não é deste aluno.'))

    @property
    def is_today(self):
        return timezone.localdate(self.started_at) == timezone.localdate()


class SessionShare(models.Model):
    """Treino próprio de um dia, que o aluno mostrou a um professor dele."""

    session = models.ForeignKey(
        WorkoutSession,
        on_delete=models.CASCADE,
        related_name='shares',
        verbose_name=_('treino realizado'),
    )
    link = models.ForeignKey(
        TeacherStudent,
        on_delete=models.PROTECT,
        related_name='session_shares',
        verbose_name=_('vínculo'),
    )
    created_at = models.DateTimeField(_('compartilhado em'), auto_now_add=True)

    class Meta:
        verbose_name = _('treino compartilhado')
        verbose_name_plural = _('treinos compartilhados')
        constraints = [
            models.UniqueConstraint(
                fields=['session', 'link'], name='unique_session_share'
            ),
        ]

    def __str__(self):
        return f'{self.session} / {self.link}'


class PerformedSet(models.Model):
    """Etapa de uma série realizada, com cópia do que estava planejado."""

    session = models.ForeignKey(
        WorkoutSession,
        on_delete=models.CASCADE,
        related_name='performed_sets',
        verbose_name=_('treino realizado'),
    )
    exercise = models.ForeignKey(
        Exercise,
        on_delete=models.PROTECT,
        related_name='performed_sets',
        verbose_name=_('exercício'),
    )
    # Posição na ficha: o mesmo exercício pode aparecer mais de uma vez.
    exercise_order = models.PositiveSmallIntegerField(_('ordem do exercício'))
    set_number = models.PositiveSmallIntegerField(_('série'))
    stage = models.PositiveSmallIntegerField(_('etapa'), default=1)
    measure = models.CharField(_('medido por'), max_length=10, choices=Measure)
    target = models.PositiveIntegerField(_('meta'))
    target_load = models.DecimalField(
        _('carga sugerida (kg)'),
        max_digits=6,
        decimal_places=2,
        null=True,
        blank=True,
    )
    performed = models.PositiveIntegerField(_('realizado'))
    load = models.DecimalField(
        _('carga usada (kg)'),
        max_digits=6,
        decimal_places=2,
        null=True,
        blank=True,
    )

    class Meta:
        verbose_name = _('série realizada')
        verbose_name_plural = _('séries realizadas')
        ordering = ['exercise_order', 'set_number', 'stage']
        constraints = [
            models.UniqueConstraint(
                fields=['session', 'exercise_order', 'set_number', 'stage'],
                name='unique_performed_set_stage',
                violation_error_message=_(
                    'Esta etapa da série já foi anotada.'
                ),
            ),
            models.CheckConstraint(
                condition=Q(load__isnull=True) | Q(load__gte=0),
                name='performed_set_load_not_negative',
                violation_error_message=_('A carga não pode ser negativa.'),
            ),
        ]

    def __str__(self):
        return (
            gettext('%(exercise)s: série %(set_number)s, etapa %(stage)s')
            % {
                'exercise': self.exercise,
                'set_number': self.set_number,
                'stage': self.stage,
            }
        )
