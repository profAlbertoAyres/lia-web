"""Execução do treino."""
import datetime
from itertools import groupby

from django.db import transaction
from django.db.models import Count, Max, Q
from django.utils import timezone
from django.utils.translation import gettext

from accounts.models import LinkStatus, StudentProfile, TeacherStudent

from .models import (
    PerformedSet,
    Workout,
    WorkoutSession,
    describe_sets,
    describe_stage,
)


def get_current_workouts(links):
    """O treino em uso com cada professor: o ativo ou, sem ele, o vencido."""
    links = (
        links.filter(status=LinkStatus.APPROVED)
        .select_related('teacher__user')
        .order_by('teacher__user__name', 'pk')
    )
    workouts = []
    for link in links:
        started = Workout.objects.filter(link=link).select_related(
            'link__teacher__user'
        )
        workout = (
            started.active().first()
            or started.expired().order_by('-end_date').first()
        )
        if workout:
            workouts.append(workout)
    return workouts


def get_queue(workout):
    """Fichas em fila: a feita por último vai para o fim.

    A ficha com anotação aberta hoje fica na frente, para o aluno continuar.
    """
    sheets = list(
        workout.sheets.annotate(
            exercise_count=Count('sheet_exercises', distinct=True),
            last_done=Max('sessions__finished_at'),
        ).filter(exercise_count__gt=0)
    )
    open_ids = set(
        WorkoutSession.objects.filter(
            sheet__in=sheets, finished_at=None
        ).values_list('sheet_id', flat=True)
    )
    for sheet in sheets:
        sheet.in_progress = sheet.pk in open_ids
    never = datetime.datetime.min.replace(tzinfo=datetime.UTC)
    return sorted(
        sheets,
        key=lambda sheet: (
            not sheet.in_progress,
            sheet.last_done or never,
            sheet.order,
            sheet.pk,
        ),
    )


def get_today_session(sheet):
    return sheet.sessions.filter(
        started_at__date=timezone.localdate()
    ).first()


def get_performed(session):
    """Séries anotadas, por exercício e posição; só o que foi feito."""
    performed = {}
    if session:
        for row in session.performed_sets.select_related('exercise'):
            key = (row.exercise_id, row.exercise_order)
            performed.setdefault(key, []).append(row)
    return {
        key: rows
        for key, rows in performed.items()
        if any(row.performed for row in rows)
    }


def describe_performed(rows):
    """Resumo do que foi feito; série ou etapa com zero não entra."""
    sets = {}
    for row in rows:
        if row.performed:
            sets.setdefault(row.set_number, []).append(
                (row.performed, row.load)
            )
    return describe_sets(rows[0].measure, sets)


def get_last_time(workout, exercise, session=None):
    """Última vez com o mesmo professor ou, no treino próprio, sem ele."""
    rows = PerformedSet.objects.filter(
        session__link=workout.link_id,
        session__student=workout.student_id,
        exercise=exercise,
        performed__gt=0,
    ).select_related('session')
    if session:
        rows = rows.exclude(session=session)
    return describe_last(rows)


def describe_last(rows):
    """Data e resumo da vez mais recente entre as séries informadas."""
    last = rows.order_by('-session__started_at', 'exercise_order').first()
    if last is None:
        return None
    same = rows.filter(
        session=last.session, exercise_order=last.exercise_order
    )
    return {
        'date': last.session.started_at,
        'lines': describe_performed(list(same)),
    }


def compare_session(session):
    """Planejado e feito, série por série, na ordem da ficha."""
    rows = session.performed_sets.select_related('exercise')
    exercises = []
    for _, group in groupby(rows, key=lambda row: row.exercise_order):
        group = list(group)
        exercises.append({
            'exercise': group[0].exercise,
            'done': any(row.performed for row in group),
            'sets': [
                {
                    'number': row.set_number,
                    'stage': row.stage,
                    'planned': describe_stage(
                        row.measure, row.target, row.target_load
                    ),
                    'performed': describe_stage(
                        row.measure, row.performed, row.load
                    )
                    if row.performed
                    else gettext('Não fez'),
                    'is_different': (row.performed, row.load)
                    != (row.target, row.target_load),
                }
                for row in group
            ],
        })
    return exercises


@transaction.atomic
def record_exercises(sheet, results, user, set_number=None):
    """Grava o que foi feito. `results` traz pares de exercício e valores.

    Os valores são {(série, etapa): (realizado, carga)}. Anotar de novo
    substitui o que havia, para o clique repetido não duplicar. Com
    `set_number`, grava só essa série e mantém as outras.
    """
    workout = sheet.workout
    # Trava o dono do treino, para dois cliques não abrirem duas anotações.
    if workout.student_id:
        StudentProfile.objects.select_for_update().get(pk=workout.student_id)
    else:
        TeacherStudent.objects.select_for_update().get(pk=workout.link_id)
    session = get_today_session(sheet) or WorkoutSession.objects.create(
        link_id=workout.link_id,
        student_id=workout.student_id,
        sheet=sheet,
        workout_name=workout.name,
        sheet_name=sheet.name,
        recorded_by=user,
    )
    for item, values in results:
        _replace_rows(session, item, values, set_number)
    return session


@transaction.atomic
def undo_exercises(session, items):
    """Volta os exercícios para "a fazer"."""
    for item in items:
        if session.finished_at:
            _replace_rows(session, item, {})
        else:
            _get_rows(session, item).delete()
    if not session.performed_sets.filter(performed__gt=0).exists():
        session.delete()


@transaction.atomic
def finish_session(session, finished_at=None):
    """Conclui a ficha. O que faltou fica gravado com zero."""
    if session.sheet:
        for item in session.sheet.sheet_exercises.select_related('exercise'):
            _fill_missing(session, item)
    session.finished_at = finished_at or timezone.now()
    session.save()


def close_old_sessions(student):
    """Fecha o que ficou aberto em dias anteriores, com o que foi feito."""
    sessions = WorkoutSession.objects.filter(
        Q(link__student=student) | Q(student=student),
        finished_at=None,
        started_at__date__lt=timezone.localdate(),
    ).select_related('sheet')
    for session in sessions:
        day = timezone.localdate(session.started_at)
        finish_session(
            session,
            timezone.make_aware(
                datetime.datetime.combine(day, datetime.time.max)
            ),
        )


def _get_rows(session, item):
    return session.performed_sets.filter(exercise_order=item.order)


def _replace_rows(session, item, values, set_number=None):
    rows = _get_rows(session, item)
    planned = item.prescribed_sets.all()
    if set_number:
        # Se o exercício desta posição foi trocado, o anterior sai inteiro.
        rows = rows.filter(
            Q(set_number=set_number) | ~Q(exercise=item.exercise_id)
        )
        planned = [row for row in planned if row.set_number == set_number]
    rows.delete()
    _create_rows(session, item, planned, values)


def _fill_missing(session, item):
    """Grava com zero as séries que não foram anotadas."""
    done = set(
        _get_rows(session, item)
        .filter(exercise=item.exercise_id)
        .values_list('set_number', flat=True)
    )
    if not done:
        _replace_rows(session, item, {})
        return
    missing = [
        row
        for row in item.prescribed_sets.all()
        if row.set_number not in done
    ]
    _create_rows(session, item, missing, {})


def _create_rows(session, item, planned_sets, values):
    PerformedSet.objects.bulk_create(
        PerformedSet(
            session=session,
            exercise_id=item.exercise_id,
            exercise_order=item.order,
            set_number=planned.set_number,
            stage=planned.stage,
            measure=item.exercise.measure,
            target=planned.target,
            target_load=planned.load,
            performed=performed,
            load=load,
        )
        for planned in planned_sets
        for performed, load in [
            values.get((planned.set_number, planned.stage), (0, None))
        ]
    )
