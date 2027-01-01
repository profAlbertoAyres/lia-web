"""Regras das cobranças do professor ao aluno."""
import datetime
from dataclasses import dataclass

from django.core.exceptions import ValidationError
from django.db import transaction
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext, ngettext

from accounts.models import LinkStatus
from core.dates import add_month
from notifications.services import notify
from scheduling.models import Lesson, LessonStatus

from .models import (
    BillingKind,
    BillingRelease,
    Charge,
    DueRule,
    Package,
    PackageUse,
    get_plan,
    get_settings,
)

DUE_SOON_DAYS = 3


@dataclass(frozen=True)
class Access:
    """O que o aluno pode fazer com este professor, e por que não pode."""

    can_train: bool = True
    can_schedule: bool = True
    reason: str = ''


def get_access(link):
    """Único lugar que decide o bloqueio do aluno."""
    update_per_lesson_charges(link)
    blocking = _get_blocking_charges(link)
    if any(charge.kind == BillingKind.MONTHLY for charge in blocking):
        return Access(
            can_train=False,
            can_schedule=False,
            reason=gettext(
                'Sua mensalidade está em atraso. Fale com seu professor para '
                'voltar a treinar e marcar aulas.'
            ),
        )
    if blocking:
        return Access(
            can_schedule=False,
            reason=gettext(
                'Você tem uma cobrança em atraso. Fale com seu professor para '
                'voltar a marcar aulas.'
            ),
        )
    return Access()


def _get_blocking_charges(link):
    # Sem poder anotar pagamentos, o professor não teria como desbloquear.
    if link.teacher.is_read_only or is_released(link):
        return []
    tolerance = get_settings(link.teacher).tolerance_days
    limit = timezone.localdate() - datetime.timedelta(days=tolerance)
    return list(
        Charge.objects.unpaid().filter(link=link, due_date__lt=limit)
    )


def is_released(link):
    return BillingRelease.objects.filter(
        link=link, until__gte=timezone.localdate()
    ).exists()


def check_can_schedule(link, replaces=None):
    """Chamada antes de qualquer pedido de aula do aluno."""
    if link.teacher.is_read_only:
        raise ValidationError(
            gettext('Este professor não está recebendo pedidos no momento.')
        )
    access = get_access(link)
    if not access.can_schedule:
        raise ValidationError(access.reason)
    plan = get_plan(link)
    if plan and plan.kind == BillingKind.PACKAGE:
        # Na troca, a aula antiga devolve o lugar dela no pacote.
        extra = 1 if replaces else 0
        if get_available_lessons(link) + extra <= 0:
            raise ValidationError(
                gettext('Seu pacote está sem saldo. Fale com seu professor.')
            )


def get_balance(link):
    """Aulas que ainda não foram descontadas dos pacotes válidos."""
    return sum(
        package.lessons - package.used
        for package in Package.objects.filter(link=link).with_balance()
    )


def get_available_lessons(link):
    """Saldo menos os pedidos que esperam resposta."""
    waiting = Lesson.objects.filter(
        link=link,
        status=LessonStatus.REQUESTED,
        starts_at__gt=timezone.now(),
        replaces=None,
    ).count()
    return get_balance(link) - waiting


@transaction.atomic
def sync_lesson(lesson):
    """Ajusta pacote e cobrança avulsa quando a aula muda."""
    plan = get_plan(lesson.link)
    if Lesson.objects.charged().filter(pk=lesson.pk).exists():
        if (
            plan
            and plan.kind == BillingKind.SINGLE
            and plan.amount
            and lesson.fixed_lesson_id is None
            and timezone.localdate(lesson.starts_at) >= plan.starts_on
        ):
            day = timezone.localdate(lesson.starts_at)
            Charge.objects.get_or_create(
                lesson=lesson,
                defaults={
                    'link': lesson.link,
                    'kind': BillingKind.SINGLE,
                    'description': (
                        gettext('Aula de %(day)s')
                        % {'day': f'{day:%d/%m/%Y}'}
                    ),
                    'amount': plan.amount,
                    'due_date': day,
                },
            )
    else:
        PackageUse.objects.filter(lesson=lesson).delete()
        Charge.objects.unpaid().filter(lesson=lesson).delete()
    use_packages(lesson.link)


def use_packages(link):
    """Desconta dos pacotes as aulas ainda sem pacote, da mais antiga."""
    plan = get_plan(link)
    if plan is None or plan.kind != BillingKind.PACKAGE:
        return
    lessons = (
        Lesson.objects.charged()
        .filter(
            link=link,
            package_use=None,
            starts_at__date__gte=plan.starts_on,
        )
        .order_by('starts_at', 'pk')
    )
    for lesson in lessons:
        day = timezone.localdate(lesson.starts_at)
        package = next(
            (
                package
                for package in Package.objects.filter(link=link)
                if (package.expires_on is None or package.expires_on >= day)
                and package.uses.count() < package.lessons
            ),
            None,
        )
        if package:
            PackageUse.objects.create(package=package, lesson=lesson)


@transaction.atomic
def set_plan(plan, previous_kind, first_due_date=None):
    """Troca a forma de cobrança. As cobranças já criadas continuam."""
    if previous_kind != plan.kind:
        if previous_kind == BillingKind.PER_LESSON:
            # Cobra as aulas do mês em curso antes de mudar.
            update_per_lesson_charges(plan.link, close_current=True)
        plan.starts_on = timezone.localdate()
    plan.save()
    if plan.kind == BillingKind.MONTHLY and first_due_date:
        create_monthly_charge(plan, first_due_date)
    use_packages(plan.link)


def get_suggested_plan(link):
    """Valores iniciais da cobrança, a partir do plano que o aluno escolheu.

    "Por aula" pode ser avulsa ou por aula atendida: o professor decide.
    """
    interest = link.interest_plan
    if interest is None:
        return {}
    kinds = {
        interest.Period.MONTH: BillingKind.MONTHLY,
        interest.Period.PACKAGE: BillingKind.PACKAGE,
    }
    kind = kinds.get(interest.period, '')
    # No pacote, o valor entra na tela seguinte.
    amount = None if kind == BillingKind.PACKAGE else interest.amount
    return {'kind': kind, 'amount': amount}


def notify_plan(plan):
    """O aluno não precisa aceitar: só fica sabendo do combinado."""
    notify(
        plan.link.student.user,
        gettext('%(teacher)s registrou sua forma de cobrança. %(plan)s.')
        % {'teacher': plan.link.teacher, 'plan': plan},
        reverse('my_payments'),
    )


def has_open_monthly_charge(link):
    return Charge.objects.unpaid().filter(
        link=link, kind=BillingKind.MONTHLY
    ).exists()


def create_monthly_charge(plan, due_date, due_day=None):
    return Charge.objects.create(
        link=plan.link,
        kind=BillingKind.MONTHLY,
        description=(
            gettext('Mensalidade de %(due_date)s')
            % {'due_date': f'{due_date:%m/%Y}'}
        ),
        amount=plan.amount,
        due_date=due_date,
        due_day=due_day or due_date.day,
    )


def get_due_rule(plan):
    """Regra do aluno ou, sem ela, a padrão do professor."""
    defaults = get_settings(plan.link.teacher)
    return plan.due_rule or defaults.due_rule, plan.due_day or defaults.due_day


@transaction.atomic
def pay_charge(charge, paid_on, user):
    """Marca como paga e, na mensalidade, gera a próxima."""
    charge = Charge.objects.select_for_update().get(pk=charge.pk)
    if charge.paid_on:
        raise ValidationError(gettext('Esta cobrança já está paga.'))
    charge.paid_on = paid_on
    charge.recorded_by = user
    charge.save()
    plan = get_plan(charge.link)
    if (
        charge.kind == BillingKind.MONTHLY
        and plan
        and plan.kind == BillingKind.MONTHLY
        and charge.link.status == LinkStatus.APPROVED
        and not has_open_monthly_charge(charge.link)
    ):
        rule, fixed_day = get_due_rule(plan)
        day = fixed_day if rule == DueRule.FIXED_DAY else charge.due_day
        create_monthly_charge(plan, add_month(charge.due_date, day), day)
    return charge


@transaction.atomic
def undo_payment(charge):
    """Desfaz o pagamento e apaga a mensalidade seguinte, se em aberto."""
    if charge.kind == BillingKind.MONTHLY:
        following = Charge.objects.filter(
            link=charge.link,
            kind=BillingKind.MONTHLY,
            due_date__gt=charge.due_date,
        )
        if following.paid().exists():
            raise ValidationError(
                gettext(
                    'Desfaça primeiro o pagamento da mensalidade mais recente.'
                )
            )
        following.delete()
    charge.paid_on = None
    charge.recorded_by = None
    charge.save()


@transaction.atomic
def create_package(package, amount, due_date):
    package.charge = Charge.objects.create(
        link=package.link,
        kind=BillingKind.PACKAGE,
        description=(
            gettext('Pacote de %(lessons)s aulas')
            % {'lessons': package.lessons}
        ),
        amount=amount,
        due_date=due_date,
    )
    package.save()
    use_packages(package.link)


@transaction.atomic
def update_per_lesson_charges(link, close_current=False):
    """Soma as aulas de cada mês encerrado que ainda não foi cobrado."""
    plan = get_plan(link)
    if plan is None or plan.kind != BillingKind.PER_LESSON:
        return
    today = timezone.localdate()
    start = plan.starts_on
    last = (
        Charge.objects.filter(link=link)
        .exclude(period_start=None)
        .order_by('-period_start')
        .first()
    )
    if last:
        start = max(start, add_month(last.period_start.replace(day=1)))
    while start <= today:
        following = add_month(start.replace(day=1))
        if following > today and not close_current:
            break
        lessons = Lesson.objects.charged().filter(
            link=link,
            starts_at__date__gte=start,
            starts_at__date__lt=following,
            ends_at__lte=timezone.now(),
        )
        count = lessons.count()
        if count:
            _, day = get_due_rule(plan)
            Charge.objects.get_or_create(
                link=link,
                period_start=start,
                defaults={
                    'kind': BillingKind.PER_LESSON,
                    'description': (
                        ngettext(
                            gettext('%(count)s aula em %(month)s'),
                            gettext('%(count)s aulas em %(month)s'),
                            count,
                        )
                        % {'count': count, 'month': f'{start:%m/%Y}'}
                    ),
                    'amount': count * plan.amount,
                    'due_date': add_month(start, day),
                    'due_day': day,
                },
            )
        start = following


def notify_teacher_charges(teacher):
    """Avisa uma vez por cobrança em atraso."""
    charges = (
        Charge.objects.for_teacher(teacher)
        .overdue()
        .select_related('link__student__user')
    )
    for charge in charges:
        notify(
            teacher.user,
            gettext(
                'Cobrança em atraso de %(student)s: %(description)s, vencida '
                'em %(due_date)s.'
            )
            % {
                'student': charge.link.student,
                'description': charge.description,
                'due_date': f'{charge.due_date:%d/%m/%Y}',
            },
            reverse('student_billing', args=[charge.link_id]),
            key=f'charge-overdue-{charge.pk}-{charge.due_date}',
        )


def notify_student_charges(student):
    """Avisa o aluno antes do vencimento e quando atrasa."""
    limit = timezone.localdate() + datetime.timedelta(DUE_SOON_DAYS)
    charges = (
        Charge.objects.for_student(student)
        .unpaid()
        .filter(due_date__lte=limit)
        .select_related('link__teacher__user')
    )
    for charge in charges:
        # O verbo também forma a chave do aviso, que não é traduzida.
        if charge.is_overdue:
            verb = 'venceu'
            text = gettext('%(charge)s, com %(teacher)s, venceu em %(date)s.')
        else:
            verb = 'vence'
            text = gettext('%(charge)s, com %(teacher)s, vence em %(date)s.')
        notify(
            student.user,
            text
            % {
                'charge': charge.description,
                'teacher': charge.link.teacher,
                'date': f'{charge.due_date:%d/%m/%Y}',
            },
            reverse('my_payments'),
            key=f'charge-{verb}-{charge.pk}-{charge.due_date}',
        )
