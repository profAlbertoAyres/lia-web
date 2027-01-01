from django.contrib.auth import get_user_model
from django.db import transaction
from django.urls import reverse
from django.utils.translation import gettext

from accounts.models import ApprovalStatus
from core.enums import Role
from notifications.services import notify


@transaction.atomic
def request_gym(gym, teacher):
    """Pedido do professor. Só aparece na página depois de aprovado."""
    gym.requested_by = teacher
    gym.save()
    gym.teachers.add(teacher)
    admins = get_user_model().objects.filter(
        groups__name=Role.PLATFORM_ADMIN, is_active=True
    )
    for admin in admins:
        notify(
            admin,
            gettext('%(teacher)s pediu o cadastro da academia %(gym)s.')
            % {'teacher': teacher, 'gym': gym},
            reverse('backoffice:gym_detail', args=[gym.pk]),
        )


@transaction.atomic
def approve_gym(gym):
    gym.status = ApprovalStatus.APPROVED
    gym.rejection_reason = ''
    gym.save()
    _notify_requester(
        gym,
        gettext('A academia %(gym)s foi aprovada.')
        % {'gym': gym},
    )


@transaction.atomic
def reject_gym(gym, reason):
    gym.status = ApprovalStatus.REJECTED
    gym.rejection_reason = reason
    gym.save()
    _notify_requester(
        gym,
        gettext('A academia %(gym)s foi recusada. Veja o motivo.')
        % {'gym': gym},
    )


@transaction.atomic
def leave_gym(gym, teacher):
    """O professor tira a academia da lista; o pedido em aberto é apagado."""
    if gym.status == ApprovalStatus.PENDING and gym.requested_by == teacher:
        gym.delete()
    else:
        gym.teachers.remove(teacher)


def _notify_requester(gym, text):
    if gym.requested_by:
        notify(gym.requested_by.user, text, reverse('my_gyms'))
