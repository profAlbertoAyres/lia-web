from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse_lazy
from django.utils.translation import gettext
from django.views import View
from django.views.generic import CreateView, ListView

from accounts.models import ApprovalStatus
from core.mixins import TeacherRequiredMixin
from core.text import fold_text, matches

from .forms import GymForm
from .geocoding import GeocodingError, search_places
from .models import Gym
from .services import leave_gym, request_gym


class MyGymListView(TeacherRequiredMixin, ListView):
    """Academias do professor e, abaixo, as aprovadas que ele pode incluir."""

    template_name = 'gyms/my_gym_list.html'
    context_object_name = 'gyms'
    paginate_by = 20

    def get_queryset(self):
        self.query = self.request.GET.get('q', '').strip()
        gyms = Gym.objects.filter(status=ApprovalStatus.APPROVED).exclude(
            teachers=self.teacher
        )
        city = fold_text(self.teacher.city_display)
        return sorted(
            (
                gym
                for gym in gyms
                if matches(self.query, gym.name, gym.address_display)
            ),
            # As da cidade do professor vêm primeiro.
            key=lambda gym: (
                fold_text(gym.city_display) != city,
                fold_text(gym.name),
            ),
        )

    def get_context_data(self, **kwargs):
        return super().get_context_data(
            query=self.query,
            page_extra=urlencode({'q': self.query}),
            teacher=self.teacher,
            my_gyms=self.teacher.gyms.all(),
            **kwargs,
        )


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

    def post(self, request, pk):
        gym = get_object_or_404(Gym, pk=pk, status=ApprovalStatus.APPROVED)
        gym.teachers.add(self.teacher)
        messages.success(request, gettext('%(gym)s incluída.') % {'gym': gym})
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
