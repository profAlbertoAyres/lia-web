from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse_lazy
from django.utils.translation import gettext, ngettext
from django.views import View
from django.views.generic import CreateView, ListView

from core.mixins import TeacherRequiredMixin
from core.views import RecordSearchView

from .forms import GymForm, GymJoinForm
from .geocoding import GeocodingError, search_places
from .models import Gym
from .services import leave_gym, request_gym


class MyGymListView(TeacherRequiredMixin, ListView):
    """Academias do professor e o botão para incluir outras."""

    template_name = 'gyms/my_gym_list.html'
    context_object_name = 'my_gyms'

    def get_queryset(self):
        return self.teacher.gyms.all()

    def get_context_data(self, **kwargs):
        return super().get_context_data(
            teacher=self.teacher,
            form=GymJoinForm(teacher=self.teacher),
            **kwargs,
        )


class GymSearchView(TeacherRequiredMixin, RecordSearchView):
    """Academias que o professor pode incluir, para a janela de pesquisa."""

    def get_records(self):
        return Gym.objects.joinable_by(self.teacher)


class GymRequestView(TeacherRequiredMixin, CreateView):
    form_class = GymForm
    template_name = 'gyms/gym_request.html'
    success_url = reverse_lazy('my_gyms')

    def form_valid(self, form):
        request_gym(form.instance, self.teacher)
        messages.success(
            self.request,
            gettext(
                'Pedido enviado. A academia aparece na sua página depois de '
                'aprovada.'
            ),
        )
        return redirect(self.success_url)


class GymJoinView(TeacherRequiredMixin, View):
    http_method_names = ['post']

    def post(self, request):
        form = GymJoinForm(request.POST, teacher=self.teacher)
        if form.is_valid():
            gyms = form.cleaned_data['gyms']
            count = len(gyms)
            self.teacher.gyms.add(*gyms)
            messages.success(
                request,
                ngettext(
                    '%(count)s academia incluída.',
                    '%(count)s academias incluídas.',
                    count,
                )
                % {'count': count},
            )
        else:
            messages.error(request, gettext('Escolha as academias na lista.'))
        return redirect('my_gyms')


class GymLeaveView(TeacherRequiredMixin, View):
    http_method_names = ['post']

    def post(self, request, pk):
        gym = get_object_or_404(self.teacher.gyms, pk=pk)
        leave_gym(gym, self.teacher)
        messages.success(
            request,
            gettext('%(gym)s removida da sua lista.')
            % {'gym': gym},
        )
        return redirect('my_gyms')


class PlaceSearchView(LoginRequiredMixin, View):
    """Resultados da busca do mapa."""

    def get(self, request):
        query = request.GET.get('q', '').strip()[:200]
        if len(query) < 3:
            return JsonResponse({'places': []})
        try:
            return JsonResponse({'places': search_places(query)})
        except GeocodingError:
            return JsonResponse({'places': []}, status=502)
