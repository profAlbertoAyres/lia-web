from itertools import groupby

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import F, Q
from django.utils import timezone

from accounts.models import TeacherProfile, TeacherStudent

from .querysets import (
    ExerciseQuerySet,
    WorkoutQuerySet,
    WorkoutSessionQuerySet,
)
from .validators import validate_youtube_url


class MuscleGroup(models.Model):
    name = models.CharField('nome', max_length=60, unique=True)
    is_active = models.BooleanField('ativo', default=True)

    class Meta:
        verbose_name = 'grupo muscular'
        verbose_name_plural = 'grupos musculares'
        ordering = ['name']

    def __str__(self):
        return self.name


class Measure(models.TextChoices):
    REPS = 'reps', 'Repetições'
    TIME = 'time', 'Tempo (segundos)'
    DISTANCE = 'distance', 'Distância (metros)'


def describe_sets(measure, sets):
    """Resumo das séries: uma linha se iguais ou uma linha por série.

    `sets` traz, para o número de cada série, a lista das etapas
    (quantidade, carga).
    """
    texts = {
        number: ' + '.join(_describe_stage(measure, *stage) for stage in stages)
        for number, stages in sets.items()
    }
    if len(texts) > 1 and len(set(texts.values())) == 1:
        return [f'{len(texts)} séries: {next(iter(texts.values()))}']
    return [f'Série {number}: {text}' for number, text in texts.items()]


def _describe_stage(measure, amount, load):
    units = {
        Measure.REPS: 'repetição' if amount == 1 else 'repetições',
        Measure.TIME: 's',
        Measure.DISTANCE: 'm',
    }
    text = f'{amount} {units[measure]}'
    if load is None:
        return text
    load = f'{load:.2f}'.rstrip('0').rstrip('.').replace('.', ',')
    return f'{text} com {load} kg'


class Exercise(models.Model):
    """Exercício da biblioteca comum (sem professor) ou de um professor."""

    teacher = models.ForeignKey(
        TeacherProfile,
        on_delete=models.PROTECT,
        related_name='exercises',
        verbose_name='professor',
        null=True,
        blank=True,
    )
    muscle_group = models.ForeignKey(
        MuscleGroup,
        on_delete=models.PROTECT,
        related_name='exercises',
        verbose_name='grupo muscular',
    )
    name = models.CharField('nome', max_length=100)
    instructions = models.TextField('instruções', blank=True)
    video_url = models.URLField(
        'link do YouTube',
        blank=True,
        validators=[validate_youtube_url],
    )
    measure = models.CharField(
        'medido por',
        max_length=10,
        choices=Measure,
        default=Measure.REPS,
    )
    is_active = models.BooleanField('ativo', default=True)

    objects = ExerciseQuerySet.as_manager()

    class Meta:
        verbose_name = 'exercício'
        verbose_name_plural = 'exercícios'
        ordering = ['name']

    def __str__(self):
        return self.name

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
                'measure': 'Este exercício já está em um treino. '
                'Para medir de outra forma, cadastre outro exercício.',
            })


class Workout(models.Model):
    """Treino de um aluno ou, sem vínculo e sem datas, modelo pronto."""

    teacher = models.ForeignKey(
        TeacherProfile,
        on_delete=models.PROTECT,
        related_name='workouts',
        verbose_name='professor',
    )
    link = models.ForeignKey(
        TeacherStudent,
        on_delete=models.PROTECT,
        related_name='workouts',
        verbose_name='aluno',
        null=True,
        blank=True,
    )
    name = models.CharField('nome', max_length=100)
    start_date = models.DateField('início', null=True, blank=True)
    end_date = models.DateField('fim', null=True, blank=True)

    objects = WorkoutQuerySet.as_manager()

    class Meta:
        verbose_name = 'treino'
        verbose_name_plural = 'treinos'
        constraints = [
            models.CheckConstraint(
                condition=Q(
                    link__isnull=True,
                    start_date__isnull=True,
                    end_date__isnull=True,
                )
                | Q(
                    link__isnull=False,
                    start_date__isnull=False,
                    end_date__isnull=False,
                ),
                name='workout_dates_only_with_student',
                violation_error_message=(
                    'Informe o início e o fim do treino do aluno. '
                    'O modelo pronto não tem datas.'
                ),
            ),
            models.CheckConstraint(
                condition=Q(end_date__isnull=True)
                | Q(end_date__gte=F('start_date')),
                name='workout_end_after_start',
                violation_error_message=(
                    'O fim não pode ser antes do início.'
                ),
            ),
        ]

    def __str__(self):
        return self.name

    def clean(self):
        if self.link_id is None:
            return
        if self.link.teacher_id != self.teacher_id:
            raise ValidationError('Este aluno não é deste professor.')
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
                'O aluno já tem outro treino neste período.',
            )

    @property
    def is_template(self):
        return self.link_id is None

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
        verbose_name='treino',
    )
    name = models.CharField('nome', max_length=60)
    order = models.PositiveSmallIntegerField('ordem')

    class Meta:
        verbose_name = 'ficha'
        verbose_name_plural = 'fichas'
        ordering = ['order', 'pk']

    def __str__(self):
        return self.name


class SheetExercise(models.Model):
    sheet = models.ForeignKey(
        WorkoutSheet,
        on_delete=models.CASCADE,
        related_name='sheet_exercises',
        verbose_name='ficha',
    )
    exercise = models.ForeignKey(
        Exercise,
        on_delete=models.PROTECT,
        related_name='sheet_exercises',
        verbose_name='exercício',
    )
    order = models.PositiveSmallIntegerField('ordem')
    # Mesmo número na mesma ficha: feitos em sequência (bi-set, circuito).
    group = models.PositiveSmallIntegerField('grupo', null=True, blank=True)
    rest_seconds = models.PositiveSmallIntegerField(
        'descanso (segundos)',
        null=True,
        blank=True,
    )
    notes = models.TextField('observação', blank=True)

    class Meta:
        verbose_name = 'exercício da ficha'
        verbose_name_plural = 'exercícios da ficha'
        ordering = ['order', 'pk']

    def __str__(self):
        return f'{self.sheet} / {self.exercise}'

    def clean(self):
        if self.exercise_id is None or self.sheet_id is None:
            return
        owner_id = self.exercise.teacher_id
        if owner_id not in (None, self.sheet.workout.teacher_id):
            raise ValidationError({
                'exercise': 'Este exercício não está disponível.',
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
        verbose_name='exercício da ficha',
    )
    set_number = models.PositiveSmallIntegerField('série')
    stage = models.PositiveSmallIntegerField('etapa', default=1)
    # Repetições, segundos ou metros, conforme a medida do exercício.
    target = models.PositiveIntegerField('meta')
    load = models.DecimalField(
        'carga sugerida (kg)',
        max_digits=6,
        decimal_places=2,
        null=True,
        blank=True,
    )

    class Meta:
        verbose_name = 'série planejada'
        verbose_name_plural = 'séries planejadas'
        ordering = ['set_number', 'stage']
        constraints = [
            models.UniqueConstraint(
                fields=['sheet_exercise', 'set_number', 'stage'],
                name='unique_prescribed_set_stage',
                violation_error_message='Esta etapa da série já existe.',
            ),
            models.CheckConstraint(
                condition=Q(set_number__gte=1, stage__gte=1, target__gte=1),
                name='prescribed_set_positive_numbers',
                violation_error_message=(
                    'Série, etapa e meta devem ser maiores que zero.'
                ),
            ),
            models.CheckConstraint(
                condition=Q(load__isnull=True) | Q(load__gte=0),
                name='prescribed_set_load_not_negative',
                violation_error_message='A carga não pode ser negativa.',
            ),
        ]

    def __str__(self):
        return f'Série {self.set_number}, etapa {self.stage}'


class WorkoutSession(models.Model):
    """Treino realizado.

    Guarda cópia dos nomes: o histórico não muda se o professor alterar ou
    apagar o treino.
    """

    link = models.ForeignKey(
        TeacherStudent,
        on_delete=models.PROTECT,
        related_name='workout_sessions',
        verbose_name='aluno',
    )
    sheet = models.ForeignKey(
        WorkoutSheet,
        on_delete=models.SET_NULL,
        related_name='sessions',
        verbose_name='ficha',
        null=True,
    )
    workout_name = models.CharField('nome do treino', max_length=100)
    sheet_name = models.CharField('nome da ficha', max_length=60)
    started_at = models.DateTimeField('início', default=timezone.now)
    finished_at = models.DateTimeField('término', null=True, blank=True)
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='recorded_workout_sessions',
        verbose_name='anotado por',
    )

    objects = WorkoutSessionQuerySet.as_manager()

    class Meta:
        verbose_name = 'treino realizado'
        verbose_name_plural = 'treinos realizados'
        ordering = ['-started_at']
        constraints = [
            models.CheckConstraint(
                condition=Q(finished_at__isnull=True)
                | Q(finished_at__gte=F('started_at')),
                name='workout_session_finish_after_start',
                violation_error_message=(
                    'O término não pode ser antes do início.'
                ),
            ),
        ]

    def __str__(self):
        return f'{self.workout_name} / {self.sheet_name}'

    def clean(self):
        if self.sheet_id and self.sheet.workout.link_id != self.link_id:
            raise ValidationError('Esta ficha não é deste aluno.')


class PerformedSet(models.Model):
    """Etapa de uma série realizada, com cópia do que estava planejado."""

    session = models.ForeignKey(
        WorkoutSession,
        on_delete=models.CASCADE,
        related_name='performed_sets',
        verbose_name='treino realizado',
    )
    exercise = models.ForeignKey(
        Exercise,
        on_delete=models.PROTECT,
        related_name='performed_sets',
        verbose_name='exercício',
    )
    # Posição na ficha: o mesmo exercício pode aparecer mais de uma vez.
    exercise_order = models.PositiveSmallIntegerField('ordem do exercício')
    set_number = models.PositiveSmallIntegerField('série')
    stage = models.PositiveSmallIntegerField('etapa', default=1)
    measure = models.CharField('medido por', max_length=10, choices=Measure)
    target = models.PositiveIntegerField('meta')
    target_load = models.DecimalField(
        'carga sugerida (kg)',
        max_digits=6,
        decimal_places=2,
        null=True,
        blank=True,
    )
    performed = models.PositiveIntegerField('realizado')
    load = models.DecimalField(
        'carga usada (kg)',
        max_digits=6,
        decimal_places=2,
        null=True,
        blank=True,
    )

    class Meta:
        verbose_name = 'série realizada'
        verbose_name_plural = 'séries realizadas'
        ordering = ['exercise_order', 'set_number', 'stage']
        constraints = [
            models.UniqueConstraint(
                fields=['session', 'exercise_order', 'set_number', 'stage'],
                name='unique_performed_set_stage',
                violation_error_message='Esta etapa da série já foi anotada.',
            ),
            models.CheckConstraint(
                condition=Q(load__isnull=True) | Q(load__gte=0),
                name='performed_set_load_not_negative',
                violation_error_message='A carga não pode ser negativa.',
            ),
        ]

    def __str__(self):
        return f'{self.exercise}: série {self.set_number}, etapa {self.stage}'
