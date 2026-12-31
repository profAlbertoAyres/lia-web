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

from .models import ApprovalStatus, TeacherProfile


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
    """Quem ainda não tem senha recebe o link para criá-la."""
    user = teacher.user
    if user.has_usable_password():
        url = request.build_absolute_uri(reverse('login'))
    else:
        url = request.build_absolute_uri(
            reverse(
                'password_create',
                kwargs={
                    'uidb64': urlsafe_base64_encode(force_bytes(user.pk)),
                    'token': default_token_generator.make_token(user),
                },
            )
        )
    _send_email(
        user,
        'Seu cadastro no Lia Movimento foi aprovado',
        'accounts/email/teacher_approved.txt',
        {'url': url, 'has_password': user.has_usable_password()},
    )


def _send_email(user, subject, template_name, context):
    user.email_user(
        subject, render_to_string(template_name, {'user': user, **context})
    )
