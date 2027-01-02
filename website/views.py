from django.db.models import Prefetch
from django.shortcuts import redirect
from django.urls import reverse
from django.views.generic import ListView

from accounts.models import ApprovalStatus, TeacherProfile
from accounts.services import get_requestable_teachers
from accounts.views import TeacherCardsMixin
from core.subdomains import build_tenant_url
from gyms.models import Gym

from .forms import TeacherFilterForm

# Sorteados a cada visita. Todos aparecem em "Ver todos".
MAX_TEACHERS = 20


class HomeView(ListView):
    """Vitrine dos professores. Quem já entrou vai para a área interna."""

    template_name = 'website/home.html'
    context_object_name = 'teachers'

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            return redirect('dashboard')
        return super().dispatch(request, *args, **kwargs)

    def get_queryset(self):
        return (
            TeacherProfile.objects.open_to_students()
            .prefetch_related('modalities')
            .order_by('?')[:MAX_TEACHERS]
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        for teacher in context['teachers']:
            teacher.page_url = build_tenant_url(
                self.request, teacher.subdomain
            )
        return context


class TeacherListView(TeacherCardsMixin, ListView):
    """Todos os professores, com pesquisa e filtros.

    É para conhecer. Só o aluno que já entrou vê o botão de escolher.
    """

    template_name = 'website/teacher_list.html'

    def get_teachers(self):
        self.form = TeacherFilterForm(self.request.GET)
        gyms = Gym.objects.filter(status=ApprovalStatus.APPROVED)
        return self.form.filter(
            TeacherProfile.objects.open_to_students()
        ).prefetch_related(Prefetch('gyms', gyms, to_attr='approved_gyms'))

    def get_choose_url(self, teacher):
        if teacher.pk not in self.requestable:
            return ''
        return reverse('teacher_link_request', args=[teacher.pk])

    def get_context_data(self, **kwargs):
        user = self.request.user
        self.requestable = (
            set(get_requestable_teachers(user).values_list('pk', flat=True))
            if hasattr(user, 'student_profile')
            else set()
        )
        return super().get_context_data(
            form=self.form,
            has_filters=any(self.form.cleaned_data.values()),
            **kwargs,
        )
