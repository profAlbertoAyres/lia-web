"""Números do Início do professor."""
from django.db.models import Count, Q
from django.urls import reverse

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
                'title': 'Alunos',
                'icon': 'people',
                'url': students_url,
                'new_url': reverse('student_create'),
                'figures': [
                    {
                        'label': 'Ativos',
                        'value': TeacherStudent.objects.for_teacher(teacher)
                        .filter(status=LinkStatus.APPROVED)
                        .count(),
                        'tone': 'good',
                    },
                    {
                        'label': 'Pedidos',
                        'value': requests_count,
                        'tone': 'attention',
                    },
                ],
            },
            {
                'title': 'Treinos',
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
                        ('Ativos', 'active', 'good'),
                        ('Programados', 'scheduled', 'off'),
                        ('Vencidos', 'expired', 'bad'),
                    ]
                ],
            },
            {
                'title': 'Exercícios',
                'icon': 'collection-play',
                'url': reverse('exercises'),
                'new_url': reverse('exercise_create'),
                'figures': [
                    {
                        'label': 'Meus',
                        'value': exercises['own'],
                        'tone': 'good',
                    },
                    {
                        'label': 'Biblioteca',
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
