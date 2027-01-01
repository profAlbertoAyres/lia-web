import datetime

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext
from django.utils.translation import gettext_lazy as _

from accounts.models import TeacherProfile


class Subscription(models.Model):
    """Quanto o professor paga à plataforma. O pagamento é por fora."""

    teacher = models.OneToOneField(
        TeacherProfile,
        on_delete=models.CASCADE,
        related_name='subscription',
        verbose_name=_('professor'),
    )
    amount = models.DecimalField(
        _('valor por mês (R$)'),
        max_digits=8,
        decimal_places=2,
        validators=[MinValueValidator(0)],
    )
    tolerance_days = models.PositiveSmallIntegerField(
        _('dias de tolerância'),
        default=5,
        validators=[MaxValueValidator(60)],
        help_text=_(
            'Dias corridos depois do vencimento. Passado o prazo, o professor '
            'só consulta.'
        ),
    )
    is_active = models.BooleanField(
        _('cobrar este professor'),
        default=True,
        help_text=_('Desmarcado, não gera cobranças nem bloqueia.'),
    )

    class Meta:
        verbose_name = _('assinatura')
        verbose_name_plural = _('assinaturas')


class PlatformChargeQuerySet(models.QuerySet):
    def unpaid(self):
        return self.filter(paid_on=None).select_related(
            'teacher__subscription'
        )

    def paid(self):
        return self.exclude(paid_on=None)

    def overdue(self):
        return self.unpaid().filter(due_date__lt=timezone.localdate())

    def open(self):
        return self.unpaid().filter(due_date__gte=timezone.localdate())


class PlatformCharge(models.Model):
    """Cobrança da plataforma ao professor."""

    teacher = models.ForeignKey(
        TeacherProfile,
        on_delete=models.PROTECT,
        related_name='platform_charges',
        verbose_name=_('professor'),
    )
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
        related_name='recorded_platform_charges',
        verbose_name=_('pagamento anotado por'),
        null=True,
        blank=True,
    )

    objects = PlatformChargeQuerySet.as_manager()

    class Meta:
        verbose_name = _('cobrança da plataforma')
        verbose_name_plural = _('cobranças da plataforma')
        ordering = ['due_date', 'pk']

    def __str__(self):
        return f'{self.teacher}: {self.due_date:%d/%m/%Y}'

    @property
    def is_overdue(self):
        return self.paid_on is None and self.due_date < timezone.localdate()

    @property
    def is_blocking(self):
        subscription = self.teacher.subscription
        limit = self.due_date + datetime.timedelta(
            days=subscription.tolerance_days
        )
        return (
            self.paid_on is None
            and subscription.is_active
            and limit < timezone.localdate()
        )

    @property
    def status_label(self):
        if self.paid_on:
            return gettext('Paga')
        return gettext('Em atraso') if self.is_overdue else gettext('A vencer')
