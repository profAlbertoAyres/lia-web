"""Treino que o próprio aluno monta, separado dos treinos dos professores."""
from django.db.models import Max
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext

from notifications.services import notify

from .execution import describe_performed
from .models import PerformedSet, SessionShare, Workout


def get_own_workouts(student):
    """O atual e o anterior. Os mais antigos ficam guardados, sem aparecer."""
    return list(Workout.objects.own(student)[:2])


def get_sheets_with_loads(workout):
    """Fichas do treino com o que o aluno fez por último em cada exercício."""
    sheets = list(
        workout.sheets.prefetch_related(
            'sheet_exercises__exercise', 'sheet_exercises__prescribed_sets'
        )
    )
    last_times = get_last_times(workout)
    for sheet in sheets:
        sheet.items = list(sheet.sheet_exercises.all())
        for item in sheet.items:
            item.last_time = last_times.get((sheet.pk, item.exercise_id))
    return sheets


def get_last_times(workout):
    """Última vez de cada exercício em cada ficha, com duas consultas."""
    performed = PerformedSet.objects.filter(
        session__sheet__workout=workout, performed__gt=0
    )
    last_dates = {
        (sheet, exercise): date
        for sheet, exercise, date in performed.order_by()
        .values_list('session__sheet', 'exercise')
        .annotate(Max('session__started_at'))
    }
    found = {}
    rows = (
        performed.filter(session__started_at__in=set(last_dates.values()))
        .select_related('session')
    )
    for row in rows:
        key = (row.session.sheet_id, row.exercise_id)
        if row.session.started_at == last_dates[key]:
            found.setdefault(key, []).append(row)
    return {
        key: {
            'date': last_dates[key],
            # O mesmo exercício duas vezes na ficha: vale o primeiro.
            'lines': describe_performed([
                row
                for row in rows
                if row.exercise_order == rows[0].exercise_order
            ]),
        }
        for key, rows in found.items()
    }


def can_share(session):
    """Só o treino próprio, já concluído e no dia em que foi feito."""
    return bool(
        session.student_id and session.finished_at and session.is_today
    )


def share_session(session, link):
    """Mostra ao professor o que foi feito no dia, sem o treino montado."""
    share, created = SessionShare.objects.get_or_create(
        session=session, link=link
    )
    if created:
        day = timezone.localdate(session.started_at)
        notify(
            link.teacher.user,
            gettext('%(student)s compartilhou o treino feito em %(date)s.')
            % {'student': link.student, 'date': f'{day:%d/%m/%Y}'},
            reverse('student_shared_session', args=[link.pk, session.pk]),
        )
    return share
