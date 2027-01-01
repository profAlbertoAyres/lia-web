"""Academias: cadastro pela administração e resposta aos pedidos."""

from collections import Counter
from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.auth.mixins import PermissionRequiredMixin
from django.contrib.messages.views import SuccessMessageMixin
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils.translation import gettext
from django.utils.translation import gettext_lazy as _
from django.views import View
from django.views.generic import (
    CreateView,
    DetailView,
    FormView,
    ListView,
    UpdateView,
)

from accounts.models import ApprovalStatus
from core.text import fold_text, matches
from gyms.forms import GymForm, GymRejectionForm
from gyms.models import Gym
from gyms.services import approve_gym, reject_gym


class GymListView(PermissionRequiredMixin, ListView):
    permission_required = 'gyms.view_gym'
    template_name = 'backoffice/gym_list.html'
    context_object_name = 'gyms'
    paginate_by = 20

    def get_queryset(self):
        self.status = self.request.GET.get('status')
        if self.status not in ApprovalStatus.values:
            self.status = ApprovalStatus.PENDING
        self.query = self.request.GET.get('q', '').strip()
        gyms = [
            gym
            for gym in Gym.objects.select_related('requested_by__user')
            if matches(
                self.query,
                gym.name,
                gym.address_display,
                gym.phone,
                gym.phone_display,
                str(gym.requested_by or ''),
            )
        ]
        self.counts = Counter(gym.status for gym in gyms)
        return sorted(
            (gym for gym in gyms if gym.status == self.status),
            key=lambda gym: (fold_text(gym.name), gym.pk),
        )

    def get_query_string(self, status):
        params = {'status': status}
        if self.query:
            params['q'] = self.query
        return urlencode(params)

    def get_context_data(self, **kwargs):
        labels = [
            (ApprovalStatus.PENDING, gettext('Pendentes')),
            (ApprovalStatus.APPROVED, gettext('Aprovadas')),
            (ApprovalStatus.REJECTED, gettext('Recusadas')),
        ]
        return super().get_context_data(
            status=self.status,
            query=self.query,
            page_extra=self.get_query_string(self.status),
            tabs=[
                {
                    'value': status,
                    'label': label,
                    'count': self.counts[status],
                    'query': self.get_query_string(status),
                }
                for status, label in labels
            ],
            **kwargs,
        )


class GymSaveMixin(PermissionRequiredMixin, SuccessMessageMixin):
    model = Gym
    form_class = GymForm
    template_name = 'backoffice/gym_form.html'
    success_message = _('Academia salva.')

    def get_success_url(self):
        return reverse('backoffice:gym_detail', args=[self.object.pk])


class GymCreateView(GymSaveMixin, CreateView):
    """Cadastrada pela administração, a academia já sai aprovada."""

    permission_required = 'gyms.add_gym'

    def form_valid(self, form):
        form.instance.status = ApprovalStatus.APPROVED
        return super().form_valid(form)


class GymUpdateView(GymSaveMixin, UpdateView):
    permission_required = 'gyms.change_gym'


class GymDetailView(PermissionRequiredMixin, DetailView):
    permission_required = 'gyms.view_gym'
    template_name = 'backoffice/gym_detail.html'
    context_object_name = 'gym'
    queryset = Gym.objects.select_related('requested_by__user')


class GymApproveView(PermissionRequiredMixin, View):
    permission_required = 'gyms.change_gym'
    http_method_names = ['post']

    def post(self, request, pk):
        gym = get_object_or_404(
            Gym.objects.exclude(status=ApprovalStatus.APPROVED), pk=pk
        )
        approve_gym(gym)
        messages.success(request, gettext('Academia aprovada.'))
        return redirect('backoffice:gym_detail', pk=pk)


class GymRejectView(PermissionRequiredMixin, FormView):
    permission_required = 'gyms.change_gym'
    form_class = GymRejectionForm
    template_name = 'backoffice/gym_reject.html'

    def get_gym(self):
        return get_object_or_404(
            Gym, pk=self.kwargs['pk'], status=ApprovalStatus.PENDING
        )

    def get_context_data(self, **kwargs):
        return super().get_context_data(gym=self.get_gym(), **kwargs)

    def form_valid(self, form):
        reject_gym(self.get_gym(), form.cleaned_data['reason'])
        messages.success(self.request, gettext('Academia recusada.'))
        return redirect('backoffice:gym_detail', pk=self.kwargs['pk'])
