"""Verificação contra robôs (ALTCHA), sem serviço externo e sem aparecer."""

from django.conf import settings
from django.utils.translation import gettext_lazy as _
from django_altcha import AltchaField

MAX_NUMBER = 50_000  # Quanto maior, mais demorada a conta do navegador.


class CaptchaField(AltchaField):
    default_error_messages = {
        'required': _('A verificação contra robôs não terminou. Envie de novo.'),
        'invalid': _('A verificação venceu ou falhou. Envie de novo.'),
        'replay': _('A verificação já foi usada. Envie de novo.'),
        'error': _('A verificação falhou. Envie de novo.'),
    }

    def __init__(self, **kwargs):
        options = {
            'auto': 'onload',
            'maxnumber': MAX_NUMBER,
            'hidefooter': True,
        }
        super().__init__(**options, **kwargs)


def can_run_captcha(request):
    """O navegador só faz a conta em HTTPS ou em localhost.

    Sem HTTPS, só o desenvolvimento dispensa, para testar pelo celular.
    """
    host = request.get_host().split(':')[0]
    is_local = host in ('localhost', '127.0.0.1') or host.endswith(
        '.localhost'
    )
    return not settings.DEBUG or request.is_secure() or is_local


class CaptchaMixin:
    """Formulário público. Na tela: includes/captcha.html dentro do <form>."""

    def get_form(self, form_class=None):
        form = super().get_form(form_class)
        # A conferência de um campo (htmx) gastaria a verificação do envio.
        is_field_check = 'HX-Request' in self.request.headers
        if can_run_captcha(self.request) and not is_field_check:
            form.fields['captcha'] = CaptchaField()
        return form
