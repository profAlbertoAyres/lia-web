"""Regras da agenda."""
import datetime

from django.core.exceptions import ValidationError
from django.db import transaction
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext

from accounts.models import LinkStatus, TeacherProfile
from billing.services import check_can_schedule, sync_lesson, use_packages
from core.dates import format_when
from notifications.services import notify

from .models import (
    FixedLesson,
    Lesson,
    LessonStatus,
    RequestStatus,
    get_lesson_minutes,
    get_settings,
)

# As aulas dos horários fixos são criadas com esta antecedência.
FIXED_DAYS_AHEAD = 56
# Até quantos dias à frente o aluno pode pedir uma aula.
STUDENT_DAYS_AHEAD = 56


def make_datetime(date, time):
    return timezone.make_aware(datetime.datetime.combine(date, time))


def lock_teacher(teacher):
    """Evita que dois pedidos ocupem a mesma vaga ao mesmo tempo."""
    TeacherProfile.objects.select_for_update().get(pk=teacher.pk)


def is_day_off(teacher, date):
    return teacher.time_off.filter(
        start_date__lte=date, end_date__gte=date
    ).exists()


def create_fixed_lessons(teacher, until=None):
    """Cria as aulas dos horários fixos que ainda faltam até o dia pedido."""
    today = timezone.localdate()
    until = max(
        until or today, today + datetime.timedelta(FIXED_DAYS_AHEAD)
    )
    pending = (
        FixedLesson.objects.for_teacher(teacher)
        .filter(status=RequestStatus.ACTIVE)
        .exclude(generated_until__gte=until)
        .select_related('link__teacher__user', 'link__student__user')
    )
    for fixed in pending:
        _create_lessons(fixed, until)


@transaction.atomic
def _create_lessons(fixed, until):
    start = fixed.start_date
    if fixed.generated_until:
        start = max(
            start, fixed.generated_until + datetime.timedelta(days=1)
        )
    start += datetime.timedelta(days=(fixed.weekday - start.weekday()) % 7)
    teacher = fixed.link.teacher
    days_off = list(teacher.time_off.filter(end_date__gte=start))
    now = timezone.now()
    while start <= until:
        starts_at = make_datetime(start, fixed.start_time)
        is_off = any(
            off.start_date <= start <= off.end_date for off in days_off
        )
        if not is_off and starts_at > now:
            Lesson.objects.get_or_create(
                fixed_lesson=fixed,
                fixed_date=start,
                defaults={
                    'link': fixed.link,
                    'starts_at': starts_at,
                    'ends_at': starts_at
                    + datetime.timedelta(minutes=fixed.minutes),
                },
            )
        start += datetime.timedelta(days=7)
    fixed.generated_until = until
    fixed.save()
    use_packages(fixed.link)


def check_slot(link, starts_at, minutes, ignore=None):
    """Confere folga, lugar no horário e outra aula do mesmo aluno."""
    teacher = link.teacher
    ends_at = starts_at + datetime.timedelta(minutes=minutes)
    day = timezone.localtime(starts_at)
    if is_day_off(teacher, day.date()):
        raise ValidationError(
            gettext('Não há atendimento em %(day)s.')
            % {'day': f'{day:%d/%m/%Y}'}
        )
    lessons = Lesson.objects.busy().filter(
        starts_at__lt=ends_at, ends_at__gt=starts_at
    )
    if ignore:
        lessons = lessons.exclude(pk=ignore.pk)
    if lessons.filter(link__student=link.student_id).exists():
        raise ValidationError(
            gettext('O aluno já tem aula em %(when)s.')
            % {'when': format_when(day)}
        )
    same_teacher = list(lessons.for_teacher(teacher))
    if _count_overlap(same_teacher) >= get_settings(teacher).capacity:
        raise ValidationError(
            gettext('O horário de %(when)s já está ocupado.')
            % {'when': format_when(day)}
        )


def get_weekly_slots(link):
    """Horários da semana padrão, para o aluno pedir um fixo."""
    step = datetime.timedelta(minutes=get_settings(link.teacher).lesson_minutes)
    length = datetime.timedelta(minutes=get_lesson_minutes(link))
    day = datetime.date(2000, 1, 1)
    slots = set()
    for hours in link.teacher.working_hours.all():
        start = datetime.datetime.combine(day, hours.start_time)
        end = datetime.datetime.combine(day, hours.end_time)
        while start + length <= end:
            slots.add((hours.weekday, start.time()))
            start += step
    return sorted(slots)


def _count_overlap(lessons):
    """Maior número de aulas ao mesmo tempo."""
    return max(
        (
            sum(
                other.starts_at <= lesson.starts_at < other.ends_at
                for other in lessons
            )
            for lesson in lessons
        ),
        default=0,
    )


def get_free_slots(link, date, ignore=None):
    """Horários livres da semana padrão no dia, para este aluno."""
    teacher = link.teacher
    if is_day_off(teacher, date):
        return []
    create_fixed_lessons(teacher, date)
    step = datetime.timedelta(minutes=get_settings(teacher).lesson_minutes)
    minutes = get_lesson_minutes(link)
    now = timezone.now()
    slots = []
    for hours in teacher.working_hours.filter(weekday=date.weekday()):
        start = make_datetime(date, hours.start_time)
        end = make_datetime(date, hours.end_time)
        while start + datetime.timedelta(minutes=minutes) <= end:
            if start > now:
                try:
                    check_slot(link, start, minutes, ignore)
                except ValidationError:
                    pass
                else:
                    slots.append(start)
            start += step
    return sorted(set(slots))


@transaction.atomic
def request_lesson(link, starts_at, user, replaces=None):
    """Pedido do aluno: ocupa o lugar, mas só vale com a confirmação."""
    lock_teacher(link.teacher)
    check_can_schedule(link, replaces)
    date = timezone.localdate(starts_at)
    limit = timezone.localdate() + datetime.timedelta(STUDENT_DAYS_AHEAD)
    if date > limit or starts_at not in get_free_slots(link, date, replaces):
        raise ValidationError(gettext('Este horário não está mais livre.'))
    lesson = _create_lesson(
        link, starts_at, user, LessonStatus.REQUESTED, replaces
    )
    notify(
        link.teacher.user,
        gettext('%(student)s pediu aula em %(when)s.')
        % {'student': link.student, 'when': lesson.when},
        reverse('lesson_detail', args=[lesson.pk]),
    )
    return lesson


@transaction.atomic
def book_lesson(link, starts_at, user):
    """Marcada pelo professor, já vale."""
    lock_teacher(link.teacher)
    create_fixed_lessons(link.teacher, timezone.localdate(starts_at))
    check_slot(link, starts_at, get_lesson_minutes(link))
    lesson = _create_lesson(link, starts_at, user, LessonStatus.CONFIRMED)
    sync_lesson(lesson)
    # Aula passada é só registro do que já aconteceu.
    if not lesson.is_past:
        _notify_student(
            lesson, gettext('%(teacher)s marcou aula em %(when)s.')
        )
    return lesson


def _create_lesson(link, starts_at, user, status, replaces=None):
    return Lesson.objects.create(
        link=link,
        starts_at=starts_at,
        ends_at=starts_at
        + datetime.timedelta(minutes=get_lesson_minutes(link)),
        status=status,
        replaces=replaces,
        changed_by=user,
    )


@transaction.atomic
def answer_lesson(lesson, accepted, user):
    lesson = Lesson.objects.select_for_update().get(pk=lesson.pk)
    if lesson.status != LessonStatus.REQUESTED:
        raise ValidationError(gettext('Este pedido já foi respondido.'))
    if accepted and lesson.starts_at <= timezone.now():
        raise ValidationError(gettext('O horário deste pedido já passou.'))
    lesson.status = (
        LessonStatus.CONFIRMED if accepted else LessonStatus.REJECTED
    )
    lesson.changed_by = user
    lesson.save()
    old = lesson.replaces
    if accepted and old and old.status == LessonStatus.CONFIRMED:
        _set_cancelled(old, user)
    sync_lesson(lesson)
    _notify_student(
        lesson,
        gettext('%(teacher)s confirmou sua aula de %(when)s.')
        if accepted
        else gettext('%(teacher)s recusou sua aula de %(when)s.'),
    )
    return lesson


@transaction.atomic
def cancel_lesson(lesson, user, is_charged=False):
    """Cancelamento por qualquer um dos dois, com aviso ao outro."""
    _set_cancelled(lesson, user, is_charged)
    if user == lesson.link.teacher.user:
        _notify_student(
            lesson, gettext('%(teacher)s cancelou a aula de %(when)s.')
        )
    else:
        notify(
            lesson.link.teacher.user,
            gettext('%(student)s cancelou a aula de %(when)s.')
            % {'student': lesson.link.student, 'when': lesson.when},
            reverse('lesson_detail', args=[lesson.pk]),
        )


def _set_cancelled(lesson, user, is_charged=False):
    lesson.status = LessonStatus.CANCELLED
    lesson.is_charged = is_charged
    lesson.changed_by = user
    lesson.save()
    sync_lesson(lesson)


@transaction.atomic
def set_missed(lesson, is_missed, user):
    """Marca ou desfaz a falta do aluno."""
    lesson.status = (
        LessonStatus.MISSED if is_missed else LessonStatus.CONFIRMED
    )
    lesson.changed_by = user
    lesson.save()


@transaction.atomic
def add_fixed_lessons(link, slots, start_date, requested=False):
    """`slots` traz pares de dia da semana e horário.

    Confere as próximas semanas antes de salvar.
    """
    lock_teacher(link.teacher)
    if requested:
        check_can_schedule(link)
    create_fixed_lessons(link.teacher)
    minutes = get_lesson_minutes(link)
    created = [
        FixedLesson(
            link=link,
            weekday=weekday,
            start_time=start_time,
            minutes=minutes,
            start_date=start_date,
            status=(
                RequestStatus.REQUESTED if requested else RequestStatus.ACTIVE
            ),
        )
        for weekday, start_time in slots
    ]
    for fixed in created:
        _check_fixed(fixed)
    for fixed in created:
        fixed.save()
    days = ', '.join(str(fixed) for fixed in created)
    if requested:
        notify(
            link.teacher.user,
            gettext('%(student)s pediu horário fixo: %(days)s.')
            % {'student': link.student, 'days': days},
            reverse('schedule'),
        )
    else:
        create_fixed_lessons(link.teacher)
        notify(
            link.student.user,
            gettext('%(teacher)s marcou seu horário fixo: %(days)s.')
            % {'teacher': link.teacher, 'days': days},
            reverse('my_schedule'),
        )
    return created


def _check_fixed(fixed):
    """Folgas são puladas; horário ocupado impede."""
    teacher = fixed.link.teacher
    day = max(fixed.start_date, timezone.localdate())
    day += datetime.timedelta(days=(fixed.weekday - day.weekday()) % 7)
    until = timezone.localdate() + datetime.timedelta(FIXED_DAYS_AHEAD)
    # Um início distante também é conferido, pelo menos no primeiro dia.
    until = max(until, day)
    create_fixed_lessons(teacher, until)
    while day <= until:
        starts_at = make_datetime(day, fixed.start_time)
        if starts_at > timezone.now() and not is_day_off(teacher, day):
            check_slot(fixed.link, starts_at, fixed.minutes)
        day += datetime.timedelta(days=7)


@transaction.atomic
def answer_fixed_lesson(fixed, accepted):
    """O professor responde uma vez para todas as semanas."""
    lock_teacher(fixed.link.teacher)
    if fixed.status != RequestStatus.REQUESTED:
        raise ValidationError(gettext('Este pedido já foi respondido.'))
    if accepted:
        _check_fixed(fixed)
    fixed.status = (
        RequestStatus.ACTIVE if accepted else RequestStatus.REJECTED
    )
    fixed.save()
    if accepted:
        create_fixed_lessons(fixed.link.teacher)
    text = (
        gettext('%(teacher)s confirmou seu horário fixo: %(fixed)s.')
        if accepted
        else gettext('%(teacher)s recusou seu horário fixo: %(fixed)s.')
    )
    notify(
        fixed.link.student.user,
        text % {'teacher': fixed.link.teacher, 'fixed': fixed},
        reverse('my_schedule'),
    )


@transaction.atomic
def end_fixed_lesson(fixed, user):
    """Encerra o horário e cancela as próximas aulas dele."""
    fixed.status = RequestStatus.ENDED
    fixed.save()
    for lesson in fixed.lessons.busy().filter(starts_at__gt=timezone.now()):
        _set_cancelled(lesson, user)
    notify(
        fixed.link.student.user,
        gettext('%(teacher)s encerrou seu horário fixo: %(fixed)s.')
        % {'teacher': fixed.link.teacher, 'fixed': fixed},
        reverse('my_schedule'),
    )


def get_lessons_in(time_off):
    return (
        Lesson.objects.for_teacher(time_off.teacher)
        .busy()
        .filter(
            starts_at__gt=timezone.now(),
            starts_at__date__range=(time_off.start_date, time_off.end_date),
        )
        .select_related('link__teacher__user', 'link__student__user')
    )


@transaction.atomic
def save_time_off(time_off, user):
    """Guarda os dias sem atendimento e cancela as aulas deles."""
    for lesson in get_lessons_in(time_off):
        cancel_lesson(lesson, user)
    time_off.save()


@transaction.atomic
def delete_time_off(time_off):
    """Volta a criar as aulas fixas que foram puladas no período."""
    teacher = time_off.teacher
    time_off.delete()
    FixedLesson.objects.filter(
        link__teacher=teacher, status=RequestStatus.ACTIVE
    ).update(generated_until=None)
    create_fixed_lessons(teacher)


def cancel_link_schedule(link, user):
    """No fim do vínculo, encerra horários fixos e cancela o que viria."""
    link.fixed_lessons.filter(
        status__in=[RequestStatus.ACTIVE, RequestStatus.REQUESTED]
    ).update(status=RequestStatus.ENDED)
    for lesson in link.lessons.busy().filter(starts_at__gt=timezone.now()):
        _set_cancelled(lesson, user)


def _notify_student(lesson, text):
    link = lesson.link
    if link.status == LinkStatus.APPROVED:
        notify(
            link.student.user,
            text % {'teacher': link.teacher, 'when': lesson.when},
            reverse('my_schedule'),
        )
