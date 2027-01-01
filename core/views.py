from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect, render
from django.views.generic import View

from .navigation import AREA_SESSION_KEY, get_areas
from .text import fold_text, matches


class AreaSwitchView(LoginRequiredMixin, View):
    """Alterna entre as áreas de professor, aluno e administração."""

    http_method_names = ['post']

    def post(self, request):
        area = request.POST.get('area')
        if area not in get_areas(request.user):
            raise PermissionDenied
        request.session[AREA_SESSION_KEY] = area
        return redirect('dashboard')



class RecordSearchView(View):
    """Opções da janela de pesquisa (core/pickers.py), em ordem alfabética.

    A subclasse confere o acesso e devolve os registros em `get_records()`.
    Sem texto, vêm os primeiros: é o que a janela mostra ao abrir.
    """

    limit = 10

    def get_records(self):
        raise NotImplementedError

    def get(self, request):
        query = request.GET.get('q', '').strip()
        options = sorted(
            (
                option
                for option in (
                    record.as_option() for record in self.get_records()
                )
                if matches(query, option['name'], option['detail'])
            ),
            key=lambda option: (fold_text(option['name']), option['pk']),
        )
        return render(
            request,
            'includes/record_results.html',
            {
                'options': options[: self.limit],
                'has_more': len(options) > self.limit,
            },
        )
