from django.contrib.auth.models import Group
from django.contrib.auth.tokens import default_token_generator
from django.db import transaction
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from django.utils.text import slugify

from core.enums import Role
from core.subdomains import RESERVED_SUBDOMAINS

from .models import ApprovalStatus, LinkStatus, TeacherProfile


def suggest_subdomain(name):
    base = slugify(name).replace('-', '').replace('_', '')[:50] or 'professor'
    subdomain, number = base, 2
    while (
        subdomain in RESERVED_SUBDOMAINS
        or TeacherProfile.objects.filter(subdomain=subdomain).exists()
    ):
        subdomain, number = f'{base}{number}', number + 1
    return subdomain


@transaction.atomic
def approve_teacher(teacher, request):
    teacher.status = ApprovalStatus.APPROVED
    teacher.rejection_reason = ''
    teacher.save()
    user = teacher.user
    user.is_active = True
    user.save()
    user.groups.add(Group.objects.get(name=Role.TEACHER))
    transaction.on_commit(lambda: send_teacher_approved_email(teacher, request))


@transaction.atomic
def reject_teacher(teacher, reason):
    teacher.status = ApprovalStatus.REJECTED
    teacher.rejection_reason = reason
    teacher.save()
    transaction.on_commit(
        lambda: _send_email(
            teacher.user,
            'Seu cadastro no Lia Movimento não foi aprovado',
            'accounts/email/teacher_rejected.txt',
            {'reason': reason},
        )
    )


def send_teacher_approved_email(teacher, request):
    user = teacher.user
    _send_email(
        user,
        'Seu cadastro no Lia Movimento foi aprovado',
        'accounts/email/teacher_approved.txt',
        _access_context(user, request),
    )


@transaction.atomic
def approve_student(link, request):
    link.status = LinkStatus.APPROVED
    link.rejection_reason = ''
    link.save()
    user = link.student.user
    _open_account(user)
    user.groups.add(Group.objects.get(name=Role.STUDENT))
    transaction.on_commit(lambda: send_student_approved_email(link, request))


def _open_account(user):
    """Libera quem ainda vai criar a senha.

    Conta com senha e inativa foi desativada pela administração: o professor
    não a reativa.
    """
    if not user.has_usable_password():
        user.is_active = True
        user.save()


@transaction.atomic
def invite_student(link, request):
    """Quem já tem conta escolhe se aceita o novo professor."""
    user = link.student.user
    _open_account(user)
    transaction.on_commit(
        lambda: _send_email(
            user,
            f'Convite de {link.teacher} no Lia Movimento',
            'accounts/email/student_invited.txt',
            {'teacher': link.teacher, **_access_context(user, request)},
        )
    )


@transaction.atomic
def answer_invite(link, accepted):
    link.status = LinkStatus.APPROVED if accepted else LinkStatus.REJECTED
    link.save()
    if accepted:
        link.student.user.groups.add(Group.objects.get(name=Role.STUDENT))


@transaction.atomic
def reject_student(link, reason):
    link.status = LinkStatus.REJECTED
    link.rejection_reason = reason
    link.save()
    transaction.on_commit(
        lambda: _send_email(
            link.student.user,
            'Seu pedido no Lia Movimento não foi aprovado',
            'accounts/email/student_rejected.txt',
            {'teacher': link.teacher, 'reason': reason},
        )
    )


def send_student_approved_email(link, request):
    user = link.student.user
    _send_email(
        user,
        'Seu cadastro no Lia Movimento'
        if link.requested_by == link.RequestedBy.TEACHER
        else 'Seu pedido no Lia Movimento foi aprovado',
        'accounts/email/student_approved.txt',
        {'link': link, 'teacher': link.teacher, **_access_context(user, request)},
    )


def _access_context(user, request):
    """Quem ainda não tem senha recebe o link para criá-la."""
    has_password = user.has_usable_password()
    if has_password:
        path = reverse('login')
    else:
        path = reverse(
            'password_create',
            kwargs={
                'uidb64': urlsafe_base64_encode(force_bytes(user.pk)),
                'token': default_token_generator.make_token(user),
            },
        )
    return {
        'url': request.build_absolute_uri(path),
        'has_password': has_password,
    }


def _send_email(user, subject, template_name, context):
    user.email_user(
        subject, render_to_string(template_name, {'user': user, **context})
    )
