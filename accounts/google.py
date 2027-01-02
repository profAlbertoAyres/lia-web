"""Entrar e se cadastrar com o Google. Sem as chaves no .env, não aparece."""

import logging
import time
from smtplib import SMTPException

from authlib.common.errors import AuthlibBaseError
from authlib.integrations.django_client import OAuth
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.views import RedirectURLMixin
from django.http import Http404
from django.shortcuts import redirect
from django.urls import reverse
from django.utils.decorators import method_decorator
from django.utils.functional import cached_property
from django.utils.translation import gettext
from django.views.decorators.cache import never_cache
from django.views.generic import TemplateView, View
from joserfc.errors import JoseError
from requests import RequestException

from core.subdomains import build_site_url

from .models import ApprovalStatus, LinkStatus, User
from .services import (
    confirm_teacher_email,
    confirm_with_google,
    get_unconfirmed_students,
    link_google,
    send_google_linked_email,
)

logger = logging.getLogger(__name__)

# A biblioteca confere a origem da resposta, o PKCE e a assinatura dos dados.
oauth = OAuth()
oauth.register(
    'google',
    client_id=settings.GOOGLE_CLIENT_ID,
    client_secret=settings.GOOGLE_CLIENT_SECRET,
    server_metadata_url=(
        'https://accounts.google.com/.well-known/openid-configuration'
    ),
    client_kwargs={
        'scope': 'openid email profile',
        'code_challenge_method': 'S256',
        'default_timeout': 10,
    },
)
GOOGLE_ERRORS = (AuthlibBaseError, JoseError, RequestException, ValueError)

NEXT_KEY = 'google_next'
SIGNUP_KEY = 'google_signup'
SIGNUP_SECONDS = 60 * 60


class GoogleRefused(Exception):
    """A conta não pode entrar. A mensagem é para a pessoa."""


def identify(data):
    """Conta de quem o Google confirmou; `None` se ainda não há cadastro."""
    if not data or not data.get('email_verified'):
        raise GoogleRefused(
            gettext(
                'O Google não confirmou o seu e-mail. '
                'Entre com o e-mail e a senha.'
            )
        )
    google_id = data['sub']
    email = User.objects.normalize_email(data['email'])
    user = (
        User.objects.filter(google_id=google_id).first()
        or User.objects.filter(email=email).first()
    )
    if user is None:
        return None
    if user.google_id not in (None, google_id):
        raise GoogleRefused(
            gettext(
                'O seu cadastro está ligado a outra conta Google. '
                'Entre com o e-mail e a senha.'
            )
        )
    if get_unconfirmed_students().filter(pk=user.pk).exists():
        # Só faltava confirmar o e-mail, e o Google acabou de fazer isso.
        confirm_with_google(user, google_id)
    elif not user.is_active:
        raise GoogleRefused(get_inactive_message(user))
    elif user.google_id is None:
        link_google(user, google_id)
        send_linked_email(user)
    return user


def get_inactive_message(user):
    """Por que a conta ainda não entra."""
    teacher = getattr(user, 'teacher_profile', None)
    if teacher:
        if teacher.is_awaiting_email:
            confirm_teacher_email(teacher)
        if teacher.status == ApprovalStatus.PENDING:
            return gettext(
                'Seu cadastro de professor está aguardando aprovação. '
                'A resposta vai para o seu e-mail.'
            )
        if teacher.status == ApprovalStatus.REJECTED:
            return gettext(
                'Seu cadastro foi recusado. '
                'Veja o motivo no e-mail que enviamos.'
            )
    student = getattr(user, 'student_profile', None)
    if student and not user.has_access:
        statuses = set(student.teacher_links.values_list('status', flat=True))
        if LinkStatus.PENDING in statuses:
            return gettext(
                'Seu pedido está aguardando a aprovação do professor. '
                'A resposta vai para o seu e-mail.'
            )
        if LinkStatus.REJECTED in statuses:
            return gettext(
                'Seu pedido foi recusado. '
                'Veja o motivo no e-mail que enviamos.'
            )
    return gettext('Esta conta está desativada. Fale com a gente.')


def send_linked_email(user):
    try:
        send_google_linked_email(user)
    except (SMTPException, OSError):
        # O aviso não impede a pessoa de entrar.
        logger.exception('Falha ao avisar a ligação com o Google: %s', user.pk)


class GoogleMixin(RedirectURLMixin):
    @method_decorator(never_cache)
    def dispatch(self, request, *args, **kwargs):
        if not settings.GOOGLE_CLIENT_ID:
            raise Http404
        if request.user.is_authenticated:
            return redirect(settings.LOGIN_REDIRECT_URL)
        return super().dispatch(request, *args, **kwargs)

    def refuse(self, message):
        messages.warning(self.request, message)
        return redirect('login')

    def fail(self):
        logger.exception('Falha ao entrar com o Google')
        return self.refuse(
            gettext(
                'Não foi possível entrar com o Google. '
                'Tente de novo ou use o e-mail e a senha.'
            )
        )


class GoogleLoginView(GoogleMixin, View):
    """Leva ao Google, sempre com a escolha da conta: o celular pode ser de
    outra pessoa."""

    def get(self, request):
        # O Google só aceita o retorno no endereço principal do site.
        if request.get_host().partition(':')[0] != settings.SITE_DOMAIN:
            url = build_site_url(request, 'google_login')
            query = request.GET.urlencode()
            return redirect(f'{url}?{query}' if query else url)
        # Vazio, se o endereço pedido não for deste site.
        request.session[NEXT_KEY] = self.get_redirect_url()
        callback = request.build_absolute_uri(reverse('google_callback'))
        try:
            return oauth.google.authorize_redirect(
                request, callback, prompt='select_account'
            )
        except GOOGLE_ERRORS:
            return self.fail()


class GoogleCallbackView(GoogleMixin, View):
    def get(self, request):
        next_url = request.session.pop(NEXT_KEY, '')
        # A pessoa desistiu na tela do Google.
        if request.GET.get('error') == 'access_denied':
            return redirect('login')
        try:
            token = oauth.google.authorize_access_token(request)
        except GOOGLE_ERRORS:
            return self.fail()
        data = token.get('userinfo')
        try:
            user = identify(data)
        except GoogleRefused as refusal:
            return self.refuse(str(refusal))
        if user is None:
            request.session[SIGNUP_KEY] = {
                'id': data['sub'],
                'email': User.objects.normalize_email(data['email']),
                'name': data.get('name', ''),
                'at': time.time(),
            }
            return redirect('google_signup')
        login(request, user)
        return redirect(next_url or settings.LOGIN_REDIRECT_URL)


def read_google_signup(request):
    """O que o Google confirmou há até uma hora, neste navegador."""
    data = request.session.get(SIGNUP_KEY)
    if data and time.time() - data['at'] < SIGNUP_SECONDS:
        return data
    return None


class GoogleSignupView(GoogleMixin, TemplateView):
    """Sem conta ainda: a pessoa diz se é aluno ou professor."""

    template_name = 'accounts/google_signup.html'

    def get(self, request, *args, **kwargs):
        google = read_google_signup(request)
        if google is None:
            return redirect('login')
        return super().get(request, *args, google=google, **kwargs)


class GoogleSignupMixin:
    """Cadastro com o nome preenchido e o e-mail já confirmado pelo Google."""

    @cached_property
    def google(self):
        return read_google_signup(self.request)

    def get(self, request, *args, **kwargs):
        if 'without-google' in request.GET:
            self.forget_google()
            return redirect(request.path)
        return super().get(request, *args, **kwargs)

    def forget_google(self):
        self.request.session.pop(SIGNUP_KEY, None)

    def get_initial(self):
        initial = super().get_initial()
        if self.google:
            initial |= {
                'name': self.google['name'],
                'email': self.google['email'],
            }
        return initial

    def get_form(self, form_class=None):
        form = super().get_form(form_class)
        if self.google:
            # Vale o e-mail da sessão, nunca o enviado pelo navegador.
            form.fields['email'].disabled = True
        return form

    def get_context_data(self, **kwargs):
        return super().get_context_data(google=self.google, **kwargs)
