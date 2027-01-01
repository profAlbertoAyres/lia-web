"""Áreas do sistema e itens do menu de cada uma."""
from dataclasses import dataclass

from django.urls import reverse
from django.utils.translation import gettext_lazy as _

from .enums import Role

AREA_SESSION_KEY = 'area'


@dataclass(frozen=True)
class MenuItem:
    label: str
    icon: str
    url_name: str


HOME = MenuItem(_('Início'), 'house', 'dashboard')
ACCOUNT = MenuItem(_('Meu perfil'), 'person', 'account_edit')
NOTIFICATIONS = MenuItem(_('Notificações'), 'bell', 'notifications')

# Itens da barra do celular: no máximo quatro, além do "Mais".
MAIN_MENU = {
    Role.TEACHER: [
        HOME,
        MenuItem(_('Alunos'), 'people', 'students'),
        MenuItem(_('Treinos'), 'clipboard2-check', 'workouts'),
        MenuItem(_('Agenda'), 'calendar-week', 'schedule'),
    ],
    Role.STUDENT: [
        HOME,
        MenuItem(_('Treino'), 'clipboard2-check', 'my_workout'),
        MenuItem(_('Agenda'), 'calendar-week', 'my_schedule'),
        MenuItem(_('Evolução'), 'graph-up', 'progress'),
    ],
    Role.PLATFORM_ADMIN: [
        HOME,
        MenuItem(_('Professores'), 'person-badge', 'backoffice:teacher_list'),
        MenuItem(_(
            'Exercícios'
        ), 'collection-play', 'backoffice:exercise_list'),
        MenuItem(_('Modalidades'), 'tags', 'backoffice:modality_list'),
    ],
}

MORE_MENU = {
    Role.TEACHER: [
        MenuItem(_('Mensalidades'), 'cash-coin', 'payments'),
        MenuItem(_('Exercícios'), 'collection-play', 'exercises'),
        MenuItem(_('Minha página'), 'window', 'my_page'),
        MenuItem(_('Mensagens'), 'chat-left-text', 'contact_messages'),
        MenuItem(_('Editar perfil'), 'person-gear', 'profile_edit'),
        MenuItem(_('Minha assinatura'), 'receipt', 'my_subscription'),
    ],
    Role.STUDENT: [
        MenuItem(_('Meu treino'), 'pencil-square', 'own_workout'),
        MenuItem(_('Mensalidades'), 'cash-coin', 'my_payments'),
        MenuItem(_('Meus professores'), 'person-badge', 'my_teachers'),
        ACCOUNT,
    ],
    Role.PLATFORM_ADMIN: [
        MenuItem(_('Pagamentos'), 'cash-coin', 'backoffice:payment_list'),
        MenuItem(_('Academias'), 'building', 'backoffice:gym_list'),
        MenuItem(
            _(
                'Formas de atendimento'
            ), 'laptop', 'backoffice:service_mode_list'
        ),
        MenuItem(
            _('Grupos musculares'),
            'person-arms-up',
            'backoffice:muscle_group_list',
        ),
        ACCOUNT,
    ],
}

# Telas fora do menu: o título da barra, no computador.
EXTRA_TITLES = {
    'account_edit': ACCOUNT.label,
    'email_change': ACCOUNT.label,
    'teacher_link_choice': _('Meus professores'),
    'teacher_link_request': _('Meus professores'),
    'student_welcome': _('Meus professores'),
    'teacher_request': _('Quero ser professor'),
}

PASSWORD = MenuItem(_('Alterar senha'), 'key', 'password_change')

# No computador, ficam no botão da conta, na barra de título.
ACCOUNT_MENU = {
    Role.TEACHER: [MenuItem(_(
        'Meu perfil'
    ), 'person', 'profile_edit'), PASSWORD],
    Role.STUDENT: [ACCOUNT, PASSWORD],
    Role.PLATFORM_ADMIN: [ACCOUNT, PASSWORD],
}


def get_areas(user):
    """Áreas que a pessoa pode usar; quem tem mais de uma alterna entre elas."""
    areas = []
    teacher = getattr(user, 'teacher_profile', None)
    if teacher is not None and teacher.is_approved:
        areas.append(Role.TEACHER)
    if hasattr(user, 'student_profile'):
        areas.append(Role.STUDENT)
    if user.has_perm('accounts.view_teacherprofile'):
        areas.append(Role.PLATFORM_ADMIN)
    return areas


def get_current_area(request):
    areas = get_areas(request.user)
    match = request.resolver_match
    if (
        match
        and match.app_name == 'backoffice'
        and Role.PLATFORM_ADMIN in areas
    ):
        return Role.PLATFORM_ADMIN
    saved = request.session.get(AREA_SESSION_KEY)
    if saved in areas:
        return Role(saved)
    return areas[0] if areas else None


def build_navigation(request):
    area = get_current_area(request)
    match = request.resolver_match

    def entry(item):
        url = reverse(item.url_name)
        return {
            'label': item.label,
            'icon': item.icon,
            'url': url,
            'active': request.path.startswith(url),
        }

    main = [entry(item) for item in MAIN_MENU.get(area, [HOME])]
    more = [
        entry(item)
        for item in [NOTIFICATIONS, *MORE_MENU.get(area, []), PASSWORD]
    ]
    more[0]['count'] = unread_count = request.user.notifications.filter(
        read_at=None
    ).count()
    account = [entry(item) for item in ACCOUNT_MENU.get(area, [PASSWORD])]
    # No computador, as notificações ficam no sino.
    account_urls = {item['url'] for item in [*account, more[0]]}
    is_read_only = (
        area == Role.TEACHER and request.user.teacher_profile.is_read_only
    )
    # As cores que o professor escolheu em "Aparência" valem na área dele.
    theme = (
        getattr(request.user.teacher_profile, 'page_theme', None)
        if area == Role.TEACHER
        else None
    )
    return {
        'area': area,
        'theme': theme,
        'main': main,
        'more': more,
        'side': [item for item in more if item['url'] not in account_urls],
        'account': account,
        'unread_count': unread_count,
        'is_read_only': is_read_only,
        'title': next(
            (item['label'] for item in [*main, *more] if item['active']),
            EXTRA_TITLES.get(match.url_name, '') if match else '',
        ),
        'more_active': any(item['active'] for item in more),
        'other_areas': [a for a in get_areas(request.user) if a != area],
    }
