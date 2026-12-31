from django.conf import settings

from .subdomains import get_subdomain


class SubdomainMiddleware:
    """No endereço de um professor, só existem as páginas públicas dele."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.subdomain = get_subdomain(request)
        if request.subdomain:
            request.urlconf = settings.TENANT_URLCONF
        return self.get_response(request)
