"""Avisos de treino perto de vencer ou vencido."""
import datetime

from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext

from notifications.services import notify

from .models import Workout

EXPIRING_DAYS = 7


def get_expiring_workouts(teacher):
    """Treinos que vencem nos próximos dias, do mais próximo ao mais distante."""
    limit = timezone.localdate() + datetime.timedelta(EXPIRING_DAYS)
    return (
        Workout.objects.for_teacher(teacher)
        .active()
        .filter(end_date__lte=limit)
        .select_related('link__student__user')
        .order_by('end_date', 'pk')
    )


def notify_workout_ends(teacher):
    """Avisa uma vez por treino e data de fim; prorrogar permite novo aviso."""
    for workout in get_expiring_workouts(teacher):
        text = gettext('O treino de %(student)s vence em %(date)s.')
        _notify(teacher, workout, text, 'expiring')
    since = timezone.localdate() - datetime.timedelta(EXPIRING_DAYS)
    expired = (
        Workout.objects.for_teacher(teacher)
        .expired()
        .filter(end_date__gte=since)
        .select_related('link__student__user')
    )
    for workout in expired:
        text = gettext('O treino de %(student)s venceu em %(date)s.')
        _notify(teacher, workout, text, 'expired')


def _notify(teacher, workout, text, kind):
    notify(
        teacher.user,
        text
        % {
            'student': workout.link.student,
            'date': f'{workout.end_date:%d/%m/%Y}',
        },
        reverse('workout_detail', args=[workout.pk]),
        key=f'workout-{kind}-{workout.pk}-{workout.end_date}',
    )
