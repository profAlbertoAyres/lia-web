"""Números do Início da administração."""
from django.db.models import Count, Q
from django.urls import reverse
from django.utils.translation import gettext

from accounts.models import ApprovalStatus, Modality, TeacherProfile
from workouts.models import Exercise, MuscleGroup


def build_summary():
    # Só a biblioteca comum: os exercícios dos professores ficam de fora.
    library = Exercise.objects.filter(teacher=None)
    return {
        'cards': [
            _teacher_card(),
            _active_card(gettext(
                'Exercícios'
            ), 'collection-play', library, 'exercise'),
            _active_card(
                gettext('Grupos musculares'),
                'person-arms-up',
                MuscleGroup.objects.all(),
                'muscle_group',
            ),
            _active_card(
                gettext('Modalidades'),
                'tags',
                Modality.objects.all(),
                'modality',
                feminine=True,
            ),
        ],
        'pending_teachers': TeacherProfile.objects.awaiting_approval()
        .select_related('user')
        .order_by('pk')[:5],
        'muscle_groups': _exercises_by_muscle_group(),
    }


def _teacher_card():
    counts = TeacherProfile.objects.aggregate(
        **{
            status.value: Count('pk', filter=Q(status=status))
            for status in ApprovalStatus
        }
    )
    # Quem não confirmou o e-mail ainda não pode ser aprovado.
    counts[ApprovalStatus.PENDING] = (
        TeacherProfile.objects.awaiting_approval().count()
    )
    url = reverse('backoffice:teacher_list')
    figures = [
        (gettext('Pendentes'), ApprovalStatus.PENDING, 'attention'),
        (gettext('Aprovados'), ApprovalStatus.APPROVED, 'good'),
        (gettext('Recusados'), ApprovalStatus.REJECTED, 'bad'),
    ]
    return {
        'title': gettext('Professores'),
        'icon': 'person-badge',
        'url': url,
        'new_url': reverse('backoffice:teacher_create'),
        'figures': [
            {
                'label': label,
                'value': counts[status],
                'tone': tone,
                'url': f'{url}?status={status}',
            }
            for label, status, tone in figures
        ],
    }


def _active_card(title, icon, queryset, url_name, feminine=False):
    counts = queryset.aggregate(
        active=Count('pk', filter=Q(is_active=True)),
        inactive=Count('pk', filter=Q(is_active=False)),
    )
    return {
        'title': title,
        'icon': icon,
        'url': reverse(f'backoffice:{url_name}_list'),
        'new_url': reverse(f'backoffice:{url_name}_create'),
        'figures': [
            {
                'label': gettext('Ativas') if feminine else gettext('Ativos'),
                'value': counts['active'],
                'tone': 'good',
            },
            {
                'label': (
                    gettext('Desativadas')
                    if feminine
                    else gettext('Desativados')
                ),
                'value': counts['inactive'],
                'tone': 'off',
            },
        ],
    }


def _exercises_by_muscle_group():
    groups = list(
        MuscleGroup.objects.filter(is_active=True)
        .annotate(
            exercise_count=Count(
                'exercises',
                filter=Q(exercises__teacher=None, exercises__is_active=True),
            )
        )
        .order_by('-exercise_count', 'name')[:6]
    )
    highest = groups[0].exercise_count if groups else 0
    for group in groups:
        group.percent = (
            round(100 * group.exercise_count / highest) if highest else 0
        )
    return groups
