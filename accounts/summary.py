"""Números do Início do professor."""
from django.db.models import Count, Q
from django.urls import reverse
from django.utils.translation import gettext

from accounts.models import LinkStatus, TeacherStudent
from workouts.models import Exercise, Workout


def build_teacher_summary(teacher, requests_count):
    workouts = Workout.objects.for_teacher(teacher)
    exercises = Exercise.objects.visible_to(teacher).aggregate(
        own=Count('pk', filter=Q(teacher=teacher)),
        library=Count('pk', filter=Q(teacher=None)),
    )
    students_url = reverse('students')
    workouts_url = reverse('workouts')
    return {
        'cards': [
            {
                'title': gettext('Alunos'),
                'icon': 'people',
                'url': students_url,
                'new_url': reverse('student_create'),
                'figures': [
                    {
                        'label': gettext('Ativos'),
                        'value': TeacherStudent.objects.for_teacher(teacher)
                        .filter(status=LinkStatus.APPROVED)
                        .count(),
                        'tone': 'good',
                    },
                    {
                        'label': gettext('Pedidos'),
                        'value': requests_count,
                        'tone': 'attention',
                    },
                ],
            },
            {
                'title': gettext('Treinos'),
                'icon': 'clipboard2-check',
                'url': workouts_url,
                'new_url': reverse('workout_create'),
                'figures': [
                    {
                        'label': label,
                        'value': getattr(workouts, tab)().count(),
                        'tone': tone,
                        'url': f'{workouts_url}?tab={tab}',
                    }
                    for label, tab, tone in [
                        (gettext('Ativos'), 'active', 'good'),
                        (gettext('Programados'), 'scheduled', 'off'),
                        (gettext('Vencidos'), 'expired', 'bad'),
                    ]
                ],
            },
            {
                'title': gettext('Exercícios'),
                'icon': 'collection-play',
                'url': reverse('exercises'),
                'new_url': reverse('exercise_create'),
                'figures': [
                    {
                        'label': gettext('Meus'),
                        'value': exercises['own'],
                        'tone': 'good',
                    },
                    {
                        'label': gettext('Biblioteca'),
                        'value': exercises['library'],
                        'tone': 'off',
                    },
                ],
            },
        ],
        'next_to_end': workouts.active()
        .select_related('link__student__user')
        .order_by('end_date', 'pk')[:5],
    }
