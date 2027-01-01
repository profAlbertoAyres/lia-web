from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Count, F, Q
from django.utils import timezone
from django.utils.formats import number_format
from django.utils.translation import gettext
from django.utils.translation import gettext_lazy as _

from accounts.models import TeacherProfile, TeacherStudent
from core.querysets import TenantQuerySet
from scheduling.models import Lesson

DAY_VALIDATORS = [MinValueValidator(1), MaxValueValidator(31)]


class DueRule(models.TextChoices):
    PREVIOUS = 'previous', _('Mesmo dia do vencimento anterior')
    FIXED_DAY = 'fixed_day', _('Dia fixo do mês')


class BillingKind(models.TextChoices):
    MONTHLY = 'monthly', _('Mensalidade')
    PACKAGE = 'package', _('Pacote de aulas')
    SINGLE = 'single', _('Aula avulsa')
    PER_LESSON = 'per_lesson', _('Por aula atendida')
    FREE = 'free', _('Sem cobrança')


class BillingSettings(models.Model):
    """Regras de cobrança de cada professor."""

    teacher = models.OneToOneField(
        TeacherProfile,
        on_delete=models.CASCADE,
        related_name='billing_settings',
        verbose_name=_('professor'),
    )
    tolerance_days = models.PositiveSmallIntegerField(
        _('dias de tolerância'),
        default=5,
        validators=[MaxValueValidator(60)],
        help_text=_('Dias corridos depois do vencimento, antes do bloqueio.'),
    )
    due_rule = models.CharField(
        _('próximo vencimento da mensalidade'),
        max_length=10,
        choices=DueRule,
        default=DueRule.PREVIOUS,
    )
    due_day = models.PositiveSmallIntegerField(
        _('dia padrão de vencimento'),
        default=10,
        validators=DAY_VALIDATORS,
        help_text=_('Usado no dia fixo e na cobrança por aula atendida.'),
    )

    class Meta:
        verbose_name = _('regras de cobrança')
        verbose_name_plural = _('regras de cobrança')


class BillingPlan(models.Model):
    """Forma de cobrança do aluno. É uma por vez com cada professor."""

    link = models.OneToOneField(
        TeacherStudent,
        on_delete=models.PROTECT,
        related_name='billing_plan',
        verbose_name=_('aluno'),
    )
    kind = models.CharField(
        _('forma de cobrança'), max_length=10, choices=BillingKind
    )
    amount = models.DecimalField(
        _('valor (R$)'),
        max_digits=8,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(0)],
    )
    # Em branco, vale a regra do professor.
    due_rule = models.CharField(
        _('próximo vencimento'), max_length=10, choices=DueRule, blank=True
    )
    due_day = models.PositiveSmallIntegerField(
        _('dia de vencimento'),
        null=True,
        blank=True,
        validators=DAY_VALIDATORS,
    )
    starts_on = models.DateField(_('desde'), default=timezone.localdate)

    class Meta:
        verbose_name = _('forma de cobrança do aluno')
        verbose_name_plural = _('formas de cobrança dos alunos')

    def __str__(self):
        """Forma e valor; no pacote, o valor fica em cada um."""
        if self.kind == BillingKind.PACKAGE or not self.amount:
            return self.get_kind_display()
        return gettext('%(kind)s: R$ %(amount)s') % {
            'kind': self.get_kind_display(),
            'amount': number_format(self.amount, 2),
        }


class BillingRelease(models.Model):
    """Liberação de aluno bloqueado, até uma data."""

    link = models.OneToOneField(
        TeacherStudent,
        on_delete=models.CASCADE,
        related_name='billing_release',
        verbose_name=_('aluno'),
    )
    until = models.DateField(_('liberado até'))

    class Meta:
        verbose_name = _('liberação')
        verbose_name_plural = _('liberações')


class ChargeQuerySet(TenantQuerySet):
    def unpaid(self):
        return self.filter(paid_on=None)

    def paid(self):
        return self.exclude(paid_on=None)

    def overdue(self):
        return self.unpaid().filter(due_date__lt=timezone.localdate())

    def open(self):
        return self.unpaid().filter(due_date__gte=timezone.localdate())


class Charge(models.Model):
    """O que o aluno deve ou já pagou ao professor."""

    link = models.ForeignKey(
        TeacherStudent,
        on_delete=models.PROTECT,
        related_name='charges',
        verbose_name=_('aluno'),
    )
    kind = models.CharField(_('tipo'), max_length=10, choices=BillingKind)
    description = models.CharField(_('descrição'), max_length=100)
    amount = models.DecimalField(
        _('valor (R$)'),
        max_digits=8,
        decimal_places=2,
        validators=[MinValueValidator(0)],
    )
    due_date = models.DateField(_('vencimento'))
    # Dia combinado, para o 31 não virar 28 depois de fevereiro.
    due_day = models.PositiveSmallIntegerField(_('dia combinado'))
    paid_on = models.DateField(_('paga em'), null=True, blank=True)
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='recorded_charges',
        verbose_name=_('pagamento anotado por'),
        null=True,
        blank=True,
    )
    # Só na cobrança por aula atendida: início do período somado.
    period_start = models.DateField(_('período'), null=True, blank=True)
    lesson = models.OneToOneField(
        Lesson,
        on_delete=models.PROTECT,
        related_name='charge',
        verbose_name=_('aula'),
        null=True,
        blank=True,
    )

    objects = ChargeQuerySet.as_manager()

    class Meta:
        verbose_name = _('cobrança')
        verbose_name_plural = _('cobranças')
        ordering = ['due_date', 'pk']
        constraints = [
            models.UniqueConstraint(
                fields=['link', 'period_start'],
                name='unique_charge_period',
            ),
        ]

    def __str__(self):
        return f'{self.description} ({self.link.student})'

    def save(self, *args, **kwargs):
        if self.due_day is None:
            self.due_day = self.due_date.day
        super().save(*args, **kwargs)

    @property
    def is_overdue(self):
        return self.paid_on is None and self.due_date < timezone.localdate()

    @property
    def status_label(self):
        if self.paid_on:
            return gettext('Paga')
        return gettext('Em atraso') if self.is_overdue else gettext('A vencer')


class PackageQuerySet(TenantQuerySet):
    def with_balance(self):
        """Pacotes dentro da validade e com aula sobrando."""
        return (
            self.filter(
                Q(expires_on=None) | Q(expires_on__gte=timezone.localdate())
            )
            .annotate(used=Count('uses'))
            .filter(lessons__gt=F('used'))
        )


class Package(models.Model):
    link = models.ForeignKey(
        TeacherStudent,
        on_delete=models.PROTECT,
        related_name='packages',
        verbose_name=_('aluno'),
    )
    lessons = models.PositiveSmallIntegerField(
        _('quantidade de aulas'), validators=[MinValueValidator(1)]
    )
    expires_on = models.DateField(
        _('validade'),
        null=True,
        blank=True,
        help_text=_('Em branco, o pacote não vence.'),
    )
    charge = models.OneToOneField(
        Charge,
        on_delete=models.SET_NULL,
        related_name='package',
        verbose_name=_('cobrança'),
        null=True,
        blank=True,
    )

    objects = PackageQuerySet.as_manager()

    class Meta:
        verbose_name = _('pacote de aulas')
        verbose_name_plural = _('pacotes de aulas')
        ordering = [F('expires_on').asc(nulls_last=True), 'pk']

    @property
    def is_expired(self):
        return (
            self.expires_on is not None
            and self.expires_on < timezone.localdate()
        )


class PackageUse(models.Model):
    """Aula descontada do pacote."""

    package = models.ForeignKey(
        Package,
        on_delete=models.CASCADE,
        related_name='uses',
        verbose_name=_('pacote'),
    )
    lesson = models.OneToOneField(
        Lesson,
        on_delete=models.CASCADE,
        related_name='package_use',
        verbose_name=_('aula'),
    )

    class Meta:
        verbose_name = _('aula do pacote')
        verbose_name_plural = _('aulas do pacote')


def get_settings(teacher):
    """Regras do professor; sem cadastro, valem os padrões."""
    try:
        return teacher.billing_settings
    except BillingSettings.DoesNotExist:
        return BillingSettings(teacher=teacher)


def get_plan(link):
    return BillingPlan.objects.filter(link=link).first()
