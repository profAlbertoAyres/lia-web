from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect
from django.views.generic import TemplateView, View

from .navigation import AREA_SESSION_KEY, get_areas


class AreaSwitchView(LoginRequiredMixin, View):
    """Alterna entre as áreas de professor, aluno e administração."""

    http_method_names = ['post']

    def post(self, request):
        area = request.POST.get('area')
        if area not in get_areas(request.user):
            raise PermissionDenied
        request.session[AREA_SESSION_KEY] = area
        return redirect('dashboard')


class UnderConstructionView(LoginRequiredMixin, TemplateView):
    """Item do menu que ainda não tem tela própria."""

    template_name = 'under_construction.html'
    title = ''
