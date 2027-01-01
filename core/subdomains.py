from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.urls import reverse
from django.utils.translation import gettext
from django.utils.translation import gettext_lazy as _

RESERVED_SUBDOMAINS = {
    'admin',
    'ajuda',
    'api',
    'app',
    'backoffice',
    'blog',
    'email',
    'ftp',
    'help',
    'lia',
    'liamovimento',
    'login',
    'mail',
    'media',
    'smtp',
    'static',
    'suporte',
    'support',
    'www',
}

validate_subdomain_format = RegexValidator(
    r'^[a-z0-9]([a-z0-9-]*[a-z0-9])?\Z',
    _(
        'Use só letras sem acento, números e hífen, sem hífen no início ou no fim.'
    ),
)


def validate_subdomain_available(value):
    if value in RESERVED_SUBDOMAINS:
        raise ValidationError(
            gettext('Este endereço é reservado. Escolha outro.')
        )


def get_subdomain(request):
    """Parte do endereço antes do domínio do site; vazio no site principal."""
    host = request.get_host().split(':')[0].lower()
    suffix = f'.{settings.SITE_DOMAIN}'
    subdomain = host.removesuffix(suffix) if host.endswith(suffix) else ''
    return '' if subdomain == 'www' else subdomain


def build_tenant_url(request, subdomain, view_name='teacher_page'):
    """Endereço completo de uma tela do professor."""
    path = reverse(view_name, urlconf=settings.TENANT_URLCONF)
    return _build_url(request, f'{subdomain}.{settings.SITE_DOMAIN}', path)


def build_site_url(request, view_name):
    """Endereço completo de uma tela do site principal."""
    path = reverse(view_name, urlconf=settings.ROOT_URLCONF)
    return _build_url(request, settings.SITE_DOMAIN, path)


def _build_url(request, domain, path):
    port = request.get_host().partition(':')[2]
    return f'{request.scheme}://{domain}{":" + port if port else ""}{path}'
