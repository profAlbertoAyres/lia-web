from datetime import timedelta

from django.conf import settings
from django.contrib.auth.hashers import UNUSABLE_PASSWORD_PREFIX
from django.contrib.auth.models import Group
from django.contrib.auth.tokens import (
    PasswordResetTokenGenerator,
    default_token_generator,
)
from django.core import signing
from django.db import transaction
from django.urls import reverse
from django.utils import timezone
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from django.utils.text import slugify
from django.utils.translation import gettext

from billing.services import update_per_lesson_charges
from core.enums import Role
from core.limits import add_hit, get_count, get_ip
from core.subdomains import RESERVED_SUBDOMAINS
from core.utils.mail import send_email
from notifications.services import notify
from scheduling.services import cancel_link_schedule

from .models import (
    ApprovalStatus,
    LinkStatus,
    TeacherProfile,
    TeacherStudent,
    User,
)

EMAIL_CHANGE_SALT = 'accounts.email_change'
UNCONFIRMED_SIGNUP_DAYS = 7
HOURLY_LIMIT_PER_EMAIL = 5
HOURLY_LIMIT_PER_IP = 100


def _get_login_limits(email, request):
    return [
        ('login-email', email.strip().lower(), HOURLY_LIMIT_PER_EMAIL),
        ('login-ip', get_ip(request), HOURLY_LIMIT_PER_IP),
    ]


def is_login_blocked(email, request):
    """Senhas erradas demais na última hora, no site e no aplicativo."""
    return any(
        get_count(scope, who) >= limit
        for scope, who, limit in _get_login_limits(email, request)
    )


def count_wrong_password(email, request):
    for scope, who, _limit in _get_login_limits(email, request):
        add_hit(scope, who)


def count_password_reset(email, request):
    """Conta o pedido e diz se ele ainda cabe no limite."""
    by_ip = add_hit('password-reset-ip', get_ip(request))
    by_email = add_hit('password-reset-email', email.strip().lower())
    return by_ip <= HOURLY_LIMIT_PER_IP and by_email <= HOURLY_LIMIT_PER_EMAIL


class EmailConfirmationTokenGenerator(PasswordResetTokenGenerator):
    """Link de uso único, com o prazo de `PASSWORD_RESET_TIMEOUT`."""

    # Diferente do link de senha: um não serve no lugar do outro.
    key_salt = 'accounts.EmailConfirmationTokenGenerator'

    def _make_hash_value(self, user, timestamp):
        confirmed_at = user.teacher_profile.email_confirmed_at
        return f'{super()._make_hash_value(user, timestamp)}{confirmed_at}'


email_confirmation_token = EmailConfirmationTokenGenerator()


class StudentSignupTokenGenerator(PasswordResetTokenGenerator):
    """Link do aluno, que confirma o e-mail ao criar a senha."""

    key_salt = 'accounts.StudentSignupTokenGenerator'


student_signup_token = StudentSignupTokenGenerator()


def send_email_confirmation(teacher, request):
    user = teacher.user
    path = reverse(
        'teacher_email_confirm',
        kwargs={
            'uidb64': urlsafe_base64_encode(force_bytes(user.pk)),
            'token': email_confirmation_token.make_token(user),
        },
    )
    _send_email(
        user,
        gettext('Confirme seu e-mail no Lia Movimento'),
        'accounts/email/teacher_confirm_email.txt',
        {'url': request.build_absolute_uri(path)},
        button=gettext('Confirmar e-mail'),
    )


def get_unconfirmed_students():
    """Cadastrados por conta própria que ainda não criaram a senha.

    Quem se cadastrou pela página de um professor já nasce com vínculo.
    """
    return User.objects.filter(
        is_active=False,
        password__startswith=UNUSABLE_PASSWORD_PREFIX,
        google_id=None,
        student_profile__isnull=False,
        student_profile__teacher_links__isnull=True,
        teacher_profile__isnull=True,
    )


def send_student_signup_link(user, request):
    path = reverse(
        'student_confirm',
        kwargs={
            'uidb64': urlsafe_base64_encode(force_bytes(user.pk)),
            'token': student_signup_token.make_token(user),
        },
    )
    _send_email(
        user,
        gettext('Confirme seu e-mail no Lia Movimento'),
        'accounts/email/student_confirm_email.txt',
        {'url': request.build_absolute_uri(path)},
        button=gettext('Confirmar e-mail'),
    )


def confirm_student(user):
    """Libera a conta. Não depende da aprovação de ninguém."""
    _open_account(user)
    user.groups.add(Group.objects.get(name=Role.STUDENT))


def link_google(user, google_id):
    user.google_id = google_id
    user.save(update_fields=['google_id'])


@transaction.atomic
def confirm_with_google(user, google_id):
    """Aluno com o e-mail confirmado pelo Google: entra sem criar senha."""
    confirm_student(user)
    link_google(user, google_id)


def send_google_linked_email(user):
    _send_email(
        user,
        gettext('Sua conta foi ligada ao Google'),
        'accounts/email/google_linked.txt',
        {},
    )


def get_teacher_to_confirm(uidb64, token):
    """Devolve o professor; `None` se o link não vale mais."""
    try:
        user_pk = int(urlsafe_base64_decode(uidb64))
    except ValueError:
        return None
    teacher = (
        TeacherProfile.objects.awaiting_email()
        .select_related('user')
        .filter(user=user_pk)
        .first()
    )
    if teacher and email_confirmation_token.check_token(teacher.user, token):
        return teacher
    return None


def confirm_teacher_email(teacher):
    teacher.email_confirmed_at = timezone.now()
    teacher.save(update_fields=['email_confirmed_at'])


def is_signup_only(user):
    """Ainda não virou conta: ninguém entrou nem foi convidado com ela."""
    return not (
        user.is_active
        or user.has_access
        or hasattr(user, 'student_profile')
    )


@transaction.atomic
def delete_unconfirmed_signups():
    """Libera o e-mail e o endereço de quem não confirmou no prazo.

    Sem tarefa agendada: roda nos cadastros e na lista da administração.
    """
    limit = timezone.now() - timedelta(days=UNCONFIRMED_SIGNUP_DAYS)
    for user in get_unconfirmed_students().filter(date_joined__lt=limit):
        user.delete()
    teachers = (
        TeacherProfile.objects.awaiting_email()
        .filter(user__date_joined__lt=limit)
        .select_related('user')
    )
    for teacher in teachers:
        user = teacher.user
        # Quem virou aluno nesse meio tempo perde só o pedido de professor.
        if is_signup_only(user):
            user.delete()
        else:
            teacher.delete()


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
            gettext('Seu cadastro no Lia Movimento não foi aprovado'),
            'accounts/email/teacher_rejected.txt',
            {'reason': reason},
        )
    )


def send_teacher_approved_email(teacher, request):
    user = teacher.user
    _send_email(
        user,
        gettext('Seu cadastro no Lia Movimento foi aprovado'),
        'accounts/email/teacher_approved.txt',
        _access_context(user, request),
        button=_access_button(user),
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
    """Libera quem ainda não tem como entrar.

    Conta com senha, ou com o Google, e inativa foi desativada pela administração: o professor
    não a reativa.
    """
    if not user.has_access:
        user.is_active = True
        user.save()


@transaction.atomic
def invite_student(link, request):
    """Quem já tem conta escolhe se aceita o novo professor."""
    user = link.student.user
    _open_account(user)
    link.invites_sent += 1
    link.save()
    notify(
        user,
        gettext('%(teacher)s convidou você para ser aluno.')
        % {'teacher': link.teacher},
        reverse('dashboard'),
    )
    transaction.on_commit(
        lambda: _send_email(
            user,
            gettext('Convite de %(teacher)s no Lia Movimento')
            % {'teacher': link.teacher},
            'accounts/email/student_invited.txt',
            {'teacher': link.teacher, **_access_context(user, request)},
            button=_access_button(user),
        )
    )


@transaction.atomic
def answer_invite(link, accepted, reason=''):
    link.status = LinkStatus.APPROVED if accepted else LinkStatus.REJECTED
    link.rejection_reason = '' if accepted else reason
    link.save()
    if accepted:
        link.student.user.groups.add(Group.objects.get(name=Role.STUDENT))
    # Sem o aceite, o professor só conhece o e-mail que digitou.
    notify(
        link.teacher.user,
        gettext('%(student)s aceitou seu convite.') % {'student': link.student}
        if accepted
        else (
            gettext('%(email)s recusou seu convite.')
            % {'email': link.student.user.email}
        ),
        reverse('student_detail', args=[link.pk])
        if accepted
        else reverse('students'),
    )


@transaction.atomic
def request_teacher(student, teacher, modality, service_mode, plan=None):
    """Pedido de quem já tem conta. O professor aprova ou recusa."""
    link = TeacherStudent.objects.filter(
        teacher=teacher, student=student
    ).first() or TeacherStudent(teacher=teacher, student=student)
    link.modality = modality
    link.service_mode = service_mode
    link.interest_plan = plan
    link.status = LinkStatus.PENDING
    link.requested_by = TeacherStudent.RequestedBy.STUDENT
    link.rejection_reason = ''
    link.save()
    notify_request(link)
    return link


def notify_request(link):
    notify(
        link.teacher.user,
        gettext('%(student)s quer ser seu aluno.') % {'student': link.student},
        # No endereço do professor, as telas internas não existem.
        reverse(
            'student_detail',
            urlconf=settings.ROOT_URLCONF,
            args=[link.pk],
        ),
    )


@transaction.atomic
def end_link(link, ended_by):
    """Professor ou aluno encerra. O histórico fica com o aluno."""
    link.status = LinkStatus.ENDED
    link.save()
    cancel_link_schedule(link, ended_by)
    # As aulas do mês em curso entram na última cobrança.
    update_per_lesson_charges(link, close_current=True)
    if ended_by == link.teacher.user:
        notify(
            link.student.user,
            gettext('%(teacher)s encerrou o vínculo.')
            % {'teacher': link.teacher},
        )
    else:
        notify(
            link.teacher.user,
            gettext('%(student)s encerrou o vínculo.')
            % {'student': link.student},
            reverse('student_detail', args=[link.pk]),
        )


def get_requestable_teachers(user):
    """Professores que a pessoa logada ainda pode pedir."""
    links = TeacherStudent.objects.filter(student__user=user)
    taken = [
        link.teacher_id for link in links if not link.can_be_requested_again
    ]
    return (
        TeacherProfile.objects.open_to_students()
        .exclude(pk__in=taken)
        .exclude(user=user)
    )


def send_email_change_link(user, new_email, request):
    """A troca só vale depois do clique no link enviado ao novo e-mail."""
    token = signing.dumps(
        {'user': user.pk, 'old': user.email, 'new': new_email},
        salt=EMAIL_CHANGE_SALT,
    )
    context = {
        'user': user,
        'url': request.build_absolute_uri(
            reverse('email_confirm', args=[token])
        ),
    }
    send_email(
        new_email,
        gettext('Confirme seu novo e-mail no Lia Movimento'),
        'accounts/email/email_change.txt',
        context,
        button=gettext('Confirmar e-mail'),
    )


def read_email_change_token(token):
    """Devolve a conta e o novo e-mail; `None` se o link não vale mais."""
    try:
        data = signing.loads(
            token,
            salt=EMAIL_CHANGE_SALT,
            max_age=settings.PASSWORD_RESET_TIMEOUT,
        )
    except signing.BadSignature:
        return None
    user = User.objects.filter(
        pk=data['user'], email=data['old'], is_active=True
    ).first()
    if user is None or User.objects.filter(email=data['new']).exists():
        return None
    return user, data['new']


def change_email(user, new_email):
    old_email = user.email
    user.email = new_email
    # A conta Google era a do e-mail anterior.
    user.google_id = None
    user.save()
    send_email(
        old_email,
        gettext('O e-mail da sua conta foi trocado'),
        'accounts/email/email_changed.txt',
        {'user': user, 'new_email': new_email},
    )


@transaction.atomic
def reject_student(link, reason):
    link.status = LinkStatus.REJECTED
    link.rejection_reason = reason
    link.save()
    transaction.on_commit(
        lambda: _send_email(
            link.student.user,
            gettext('Seu pedido no Lia Movimento não foi aprovado'),
            'accounts/email/student_rejected.txt',
            {'teacher': link.teacher, 'reason': reason},
        )
    )


def send_student_approved_email(link, request):
    user = link.student.user
    _send_email(
        user,
        gettext('Seu cadastro no Lia Movimento')
        if link.requested_by == link.RequestedBy.TEACHER
        else gettext('Seu pedido no Lia Movimento foi aprovado'),
        'accounts/email/student_approved.txt',
        {'link': link, 'teacher': link.teacher, **_access_context(user, request)},
        button=_access_button(user),
    )


def _access_context(user, request):
    """Quem ainda não tem como entrar recebe o link para criar a senha."""
    if user.has_access:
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
        'has_access': user.has_access,
        'has_password': user.has_usable_password(),
        'google_enabled': bool(settings.GOOGLE_CLIENT_ID),
    }


def _access_button(user):
    return gettext('Entrar') if user.has_access else gettext('Criar senha')


def _send_email(user, subject, template_name, context, button=''):
    send_email(
        user.email, subject, template_name, {'user': user, **context}, button
    )
