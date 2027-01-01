"""Gráficos de evolução: uma linha, desenhada em SVG pelo servidor."""
from decimal import Decimal

from django.utils import timezone
from django.utils.translation import gettext

from workouts.models import Exercise, PerformedSet

from .models import Assessment

WIDTH, HEIGHT = 320, 150
LEFT, RIGHT, TOP, BOTTOM = 12, 12, 26, 24


def build_chart(title, unit, points):
    """`points` traz pares de data e valor, do mais antigo ao mais novo."""
    values = [value for _, value in points]
    low, high = min(values), max(values)
    # Variação pequena não pode parecer grande: folga mínima de 5% do valor.
    margin = max((high - low) * Decimal('0.15'), high * Decimal('0.05'), 1)
    low, high = low - margin, high + margin
    first, last = points[0][0], points[-1][0]
    days = (last - first).days or 1
    marks = []
    for date, value in points:
        x = LEFT + (WIDTH - LEFT - RIGHT) * (date - first).days / days
        y = TOP + (HEIGHT - TOP - BOTTOM) * float((high - value) / (high - low))
        marks.append(
            {'x': f'{x:.1f}', 'y': f'{y:.1f}', 'date': date, 'value': value}
        )
    return {
        'title': title,
        'unit': unit,
        'points': marks,
        'path': ' '.join(f'{mark["x"]},{mark["y"]}' for mark in marks),
        'first': marks[0],
        'last': marks[-1],
        'change': points[-1][1] - points[0][1],
    }


def build_measure_charts(assessments):
    """Um gráfico por medida que tenha sido registrada."""
    charts = []
    ordered = sorted(assessments, key=lambda item: (item.date, item.pk))
    for name in ['weight', *Assessment.MEASURES]:
        points = [
            (item.date, getattr(item, name))
            for item in ordered
            if getattr(item, name) is not None
        ]
        if points:
            label = Assessment._meta.get_field(name).verbose_name
            title, unit = label.rstrip(')').split(' (')
            charts.append(build_chart(title.capitalize(), unit, points))
    return charts


def get_done_exercises(sessions):
    """Exercícios que o aluno já fez com carga."""
    return Exercise.objects.filter(
        pk__in=PerformedSet.objects.filter(
            session__in=sessions, performed__gt=0, load__gt=0
        ).values('exercise')
    ).order_by('name')


def build_load_chart(sessions, exercise):
    """Maior carga usada em cada dia."""
    rows = PerformedSet.objects.filter(
        session__in=sessions,
        exercise=exercise,
        performed__gt=0,
        load__gt=0,
    ).values_list('session__started_at', 'load')
    best = {}
    for started_at, load in rows:
        day = timezone.localdate(started_at)
        best[day] = max(load, best.get(day, 0))
    if not best:
        return None
    return build_chart((
        gettext('Carga: %(exercise)s')
        % {'exercise': exercise}
    ), 'kg', sorted(best.items()))

