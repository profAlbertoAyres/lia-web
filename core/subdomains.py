from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator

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
    'Use só letras sem acento, números e hífen, sem hífen no início ou no fim.',
)


def validate_subdomain_available(value):
    if value in RESERVED_SUBDOMAINS:
        raise ValidationError('Este endereço é reservado. Escolha outro.')


def get_subdomain(request):
    """Parte do endereço antes do domínio do site; vazio no site principal."""
    host = request.get_host().split(':')[0].lower()
    suffix = f'.{settings.SITE_DOMAIN}'
    subdomain = host.removesuffix(suffix) if host.endswith(suffix) else ''
    return '' if subdomain == 'www' else subdomain


def build_tenant_url(request, subdomain):
    port = request.get_host().partition(':')[2]
    host = f'{subdomain}.{settings.SITE_DOMAIN}'
    return f'{request.scheme}://{host}{":" + port if port else ""}/'
