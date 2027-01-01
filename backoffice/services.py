"""Pagamento do professor à plataforma."""
from django.core.exceptions import ValidationError
from django.db import transaction
from django.urls import reverse
from django.utils.translation import gettext

from core.dates import add_month
from core.enums import Role
from notifications.services import notify

from .models import PlatformCharge


def can_change_access(teacher):
    """Só a conta que já entra. A da administração não é desativada aqui."""
    user = teacher.user
    return (
        user.has_access
        and not user.is_superuser
        and not user.groups.filter(name=Role.PLATFORM_ADMIN).exists()
    )


@transaction.atomic
def save_subscription(subscription, first_due_date=None):
    subscription.save()
    unpaid = subscription.teacher.platform_charges.unpaid()
    if subscription.is_active and first_due_date and not unpaid.exists():
        create_platform_charge(
            subscription, first_due_date, first_due_date.day
        )


def create_platform_charge(subscription, due_date, due_day):
    return PlatformCharge.objects.create(
        teacher=subscription.teacher,
        amount=subscription.amount,
        due_date=due_date,
        due_day=due_day,
    )


@transaction.atomic
def pay_platform_charge(charge, paid_on, user):
    """Marca como paga e gera a do mês seguinte."""
    charge = PlatformCharge.objects.select_for_update().get(pk=charge.pk)
    if charge.paid_on:
        raise ValidationError(gettext('Esta cobrança já está paga.'))
    charge.paid_on = paid_on
    charge.recorded_by = user
    charge.save()
    subscription = charge.teacher.subscription
    unpaid = charge.teacher.platform_charges.unpaid()
    if subscription.is_active and not unpaid.exists():
        create_platform_charge(
            subscription,
            add_month(charge.due_date, charge.due_day),
            charge.due_day,
        )


@transaction.atomic
def undo_platform_payment(charge):
    following = PlatformCharge.objects.filter(
        teacher=charge.teacher_id, due_date__gt=charge.due_date
    )
    if following.paid().exists():
        raise ValidationError(
            gettext('Desfaça primeiro o pagamento da cobrança mais recente.')
        )
    following.delete()
    charge.paid_on = None
    charge.recorded_by = None
    charge.save()


def notify_platform_charges(teacher):
    """Avisa o professor, uma vez, da cobrança vencida."""
    for charge in teacher.platform_charges.overdue():
        notify(
            teacher.user,
            gettext('Sua assinatura do Lia venceu em %(due_date)s.')
            % {'due_date': f'{charge.due_date:%d/%m/%Y}'},
            reverse('my_subscription'),
            key=f'platform-overdue-{charge.pk}-{charge.due_date}',
        )
