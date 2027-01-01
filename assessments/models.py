import uuid

from django.conf import settings
from django.core.files.storage import FileSystemStorage
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone

from accounts.models import LinkStatus, StudentProfile, TeacherStudent
from core.querysets import TenantQuerySet

# Texto do consentimento. Ao mudar o texto, mude a versão: todos aceitam de novo.
CONSENT_VERSION = '1'
ADULT_AGE = 18


def private_storage():
    """Fora da pasta pública: só a view que confere a permissão entrega."""
    return FileSystemStorage(location=settings.PRIVATE_MEDIA_ROOT)


def photo_path(instance, filename):
    """Nome sem dados do aluno."""
    return f'assessments/{uuid.uuid4().hex}.jpg'


class HealthConsent(models.Model):
    """Autorização do aluno para guardar dados de saúde e fotos."""

    student = models.OneToOneField(
        StudentProfile,
        on_delete=models.CASCADE,
        related_name='health_consent',
        verbose_name='aluno',
    )
    version = models.CharField('versão do texto', max_length=10)
    accepted_at = models.DateTimeField('aceito em', default=timezone.now)
    revoked_at = models.DateTimeField('retirado em', null=True, blank=True)

    class Meta:
        verbose_name = 'consentimento'
        verbose_name_plural = 'consentimentos'

    @property
    def is_valid(self):
        return self.revoked_at is None and self.version == CONSENT_VERSION


class AssessmentAccess(models.Model):
    """O aluno deixa este professor ver o que outros avaliaram."""

    link = models.OneToOneField(
        TeacherStudent,
        on_delete=models.CASCADE,
        related_name='assessment_access',
        verbose_name='professor',
    )
    granted_at = models.DateTimeField('autorizado em', auto_now_add=True)

    class Meta:
        verbose_name = 'acesso às avaliações'
        verbose_name_plural = 'acessos às avaliações'


class RecordQuerySet(TenantQuerySet):
    def visible_to(self, link):
        """O que o professor do vínculo pode ver deste aluno."""
        records = self.filter(link__student=link.student_id)
        if link.status != LinkStatus.APPROVED or not has_consent(link.student):
            return records.none()
        if AssessmentAccess.objects.filter(link=link).exists():
            return records
        return records.filter(link=link)


class Interview(models.Model):
    """Entrevista (anamnese). Uma por vínculo, atualizada pelo professor."""

    link = models.OneToOneField(
        TeacherStudent,
        on_delete=models.PROTECT,
        related_name='interview',
        verbose_name='aluno',
    )
    goal = models.TextField('objetivo')
    availability = models.TextField('disponibilidade para treinar', blank=True)
    medical_history = models.TextField(
        'histórico médico e doenças na família', blank=True
    )
    injuries = models.TextField('lesões, dores e limitações', blank=True)
    medication = models.TextField('medicamentos em uso', blank=True)
    habits = models.TextField('hábitos (sono, alimentação, fumo)', blank=True)
    heart_condition = models.BooleanField(
        'Um médico já disse que você tem problema de coração e só deve fazer '
        'atividade física com orientação?',
        default=False,
    )
    chest_pain_active = models.BooleanField(
        'Sente dor no peito quando faz atividade física?', default=False
    )
    chest_pain_rest = models.BooleanField(
        'No último mês, sentiu dor no peito em repouso?', default=False
    )
    dizziness = models.BooleanField(
        'Perde o equilíbrio por tontura ou já perdeu a consciência?',
        default=False,
    )
    bone_problem = models.BooleanField(
        'Tem problema nos ossos ou articulações que pode piorar com a '
        'atividade física?',
        default=False,
    )
    pressure_medication = models.BooleanField(
        'Toma remédio para pressão ou coração?', default=False
    )
    other_reason = models.BooleanField(
        'Sabe de outro motivo para não fazer atividade física?', default=False
    )
    updated_at = models.DateTimeField('atualizada em', auto_now=True)

    PARQ_FIELDS = [
        'heart_condition',
        'chest_pain_active',
        'chest_pain_rest',
        'dizziness',
        'bone_problem',
        'pressure_medication',
        'other_reason',
    ]
    TEXT_FIELDS = [
        'goal',
        'availability',
        'medical_history',
        'injuries',
        'medication',
        'habits',
    ]

    objects = RecordQuerySet.as_manager()

    class Meta:
        verbose_name = 'entrevista'
        verbose_name_plural = 'entrevistas'

    @property
    def needs_medical_advice(self):
        return any(getattr(self, name) for name in self.PARQ_FIELDS)

    def get_answers(self):
        return [
            (self._meta.get_field(name).verbose_name, getattr(self, name))
            for name in self.TEXT_FIELDS
            if getattr(self, name)
        ]

    def get_parq_yes(self):
        return [
            self._meta.get_field(name).verbose_name
            for name in self.PARQ_FIELDS
            if getattr(self, name)
        ]


def measure_field(label):
    return models.DecimalField(
        f'{label} (cm)',
        max_digits=4,
        decimal_places=1,
        null=True,
        blank=True,
        validators=[MinValueValidator(10), MaxValueValidator(300)],
    )


class Assessment(models.Model):
    """Avaliação física. Cada uma é um registro novo, com a sua data."""

    link = models.ForeignKey(
        TeacherStudent,
        on_delete=models.PROTECT,
        related_name='assessments',
        verbose_name='aluno',
    )
    date = models.DateField('data', default=timezone.localdate)
    weight = models.DecimalField(
        'peso (kg)',
        max_digits=4,
        decimal_places=1,
        validators=[MinValueValidator(20), MaxValueValidator(400)],
    )
    height = models.DecimalField(
        'altura (cm)',
        max_digits=4,
        decimal_places=1,
        validators=[MinValueValidator(80), MaxValueValidator(250)],
    )
    chest = measure_field('tórax')
    waist = measure_field('cintura')
    hip = measure_field('quadril')
    relaxed_arm = measure_field('braço relaxado')
    flexed_arm = measure_field('braço contraído')
    thigh = measure_field('coxa')
    calf = measure_field('panturrilha')
    notes = models.TextField('observações', blank=True)

    MEASURES = [
        'chest',
        'waist',
        'hip',
        'relaxed_arm',
        'flexed_arm',
        'thigh',
        'calf',
    ]

    objects = RecordQuerySet.as_manager()

    class Meta:
        verbose_name = 'avaliação'
        verbose_name_plural = 'avaliações'
        ordering = ['-date', '-pk']

    def __str__(self):
        return f'Avaliação de {self.date:%d/%m/%Y}'

    @property
    def bmi(self):
        """Índice de massa corporal."""
        meters = self.height / 100
        return round(self.weight / (meters * meters), 1)

    @property
    def waist_hip_ratio(self):
        if self.waist and self.hip:
            return round(self.waist / self.hip, 2)
        return None

    def get_measures(self):
        return [
            (self._meta.get_field(name).verbose_name, getattr(self, name))
            for name in ['weight', 'height', *self.MEASURES]
            if getattr(self, name) is not None
        ]


class AssessmentPhoto(models.Model):
    class Position(models.TextChoices):
        FRONT = 'front', 'Frente'
        SIDE = 'side', 'Lado'
        BACK = 'back', 'Costas'

    assessment = models.ForeignKey(
        Assessment,
        on_delete=models.CASCADE,
        related_name='photos',
        verbose_name='avaliação',
    )
    position = models.CharField('posição', max_length=5, choices=Position)
    image = models.ImageField(
        'foto', upload_to=photo_path, storage=private_storage
    )

    class Meta:
        verbose_name = 'foto da avaliação'
        verbose_name_plural = 'fotos da avaliação'
        ordering = ['pk']
        constraints = [
            models.UniqueConstraint(
                fields=['assessment', 'position'],
                name='unique_assessment_photo_position',
            ),
        ]


def has_consent(student):
    consent = HealthConsent.objects.filter(student=student).first()
    return (
        student.age >= ADULT_AGE and consent is not None and consent.is_valid
    )
