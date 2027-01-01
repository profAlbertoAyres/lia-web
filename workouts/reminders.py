"""Avisos de treino perto de vencer ou vencido."""
import datetime

from django.urls import reverse
from django.utils import timezone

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
        _notify(teacher, workout, 'vence', 'expiring')
    since = timezone.localdate() - datetime.timedelta(EXPIRING_DAYS)
    expired = (
        Workout.objects.for_teacher(teacher)
        .expired()
        .filter(end_date__gte=since)
        .select_related('link__student__user')
    )
    for workout in expired:
        _notify(teacher, workout, 'venceu', 'expired')


def _notify(teacher, workout, verb, kind):
    notify(
        teacher.user,
        f'O treino de {workout.link.student} {verb} em '
        f'{workout.end_date:%d/%m/%Y}.',
        reverse('workout_detail', args=[workout.pk]),
        key=f'workout-{kind}-{workout.pk}-{workout.end_date}',
    )
