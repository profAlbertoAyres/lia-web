from collections import Counter
from urllib.parse import urlencode

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.mixins import PermissionRequiredMixin
from django.contrib.messages.views import SuccessMessageMixin
from django.db import transaction
from django.db.models import Count, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.utils.translation import gettext
from django.utils.translation import gettext_lazy as _
from django.views.generic import (
    CreateView,
    DetailView,
    FormView,
    ListView,
    UpdateView,
    View,
)

from accounts.forms import RejectionForm, SubdomainForm
from accounts.models import (
    ApprovalStatus,
    LinkStatus,
    Modality,
    ServiceMode,
    TeacherProfile,
)
from accounts.services import (
    approve_teacher,
    delete_unconfirmed_signups,
    reject_teacher,
    send_email_confirmation,
    send_teacher_approved_email,
)
from accounts.views import SignupCleanupMixin
from core.text import fold_text, matches
from core.subdomains import build_tenant_url
from workouts.forms import ExerciseForm
from workouts.models import Exercise, MuscleGroup
from workouts.views import ExerciseFilterMixin

from .forms import TeacherCreateForm, TeacherUpdateForm
from .models import Subscription
from .services import can_change_access

STUDENT_COUNT = Count(
    'student_links',
    filter=Q(student_links__status=LinkStatus.APPROVED),
)


class TeacherListView(PermissionRequiredMixin, ListView):
    permission_required = 'accounts.view_teacherprofile'
    template_name = 'backoffice/teacher_list.html'
    context_object_name = 'teachers'
    paginate_by = 20

    def get_queryset(self):
        delete_unconfirmed_signups()
        self.status = self.request.GET.get('status')
        if self.status not in [
            *ApprovalStatus.values,
            TeacherProfile.AWAITING_EMAIL,
        ]:
            self.status = ApprovalStatus.PENDING
        self.query = self.request.GET.get('q', '').strip()
        teachers = [
            teacher
            for teacher in TeacherProfile.objects.select_related(
                'user'
            ).annotate(student_count=STUDENT_COUNT)
            if self.is_match(teacher)
        ]
        self.counts = Counter(teacher.stage for teacher in teachers)
        return sorted(
            (t for t in teachers if t.stage == self.status),
            key=lambda t: (fold_text(t.user.name), t.pk),
        )

    def is_match(self, teacher):
        user = teacher.user
        return matches(
            self.query,
            user.name,
            user.email,
            user.phone,
            user.phone_display,
            teacher.cref,
            teacher.cref_display,
            teacher.subdomain,
        )

    def get_query_string(self, status):
        params = {'status': status}
        if self.query:
            params['q'] = self.query
        return urlencode(params)

    def get_context_data(self, **kwargs):
        labels = [
            (ApprovalStatus.PENDING, gettext('Pendentes')),
            (TeacherProfile.AWAITING_EMAIL, gettext('Aguardando e-mail')),
            (ApprovalStatus.APPROVED, gettext('Aprovados')),
            (ApprovalStatus.REJECTED, gettext('Recusados')),
        ]
        return super().get_context_data(
            status=self.status,
            query=self.query,
            page_extra=self.get_query_string(self.status),
            domain_suffix=f'.{settings.SITE_DOMAIN}',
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


class TeacherCreateView(
    PermissionRequiredMixin, SignupCleanupMixin, CreateView
):
    """Cadastrado pela administração, o professor já sai aprovado."""

    permission_required = 'accounts.change_teacherprofile'
    form_class = TeacherCreateForm
    template_name = 'backoffice/teacher_form.html'
    extra_context = {'domain_suffix': f'.{settings.SITE_DOMAIN}'}

    def form_valid(self, form):
        with transaction.atomic():
            teacher = form.save().teacher_profile
            approve_teacher(teacher, self.request)
        messages.success(
            self.request,
            gettext(
                'Professor cadastrado. O link para criar a senha foi enviado.'
            ),
        )
        return redirect('backoffice:teacher_detail', pk=teacher.pk)


class TeacherUpdateView(
    PermissionRequiredMixin, SuccessMessageMixin, UpdateView
):
    permission_required = 'accounts.change_teacherprofile'
    queryset = TeacherProfile.objects.select_related('user')
    form_class = TeacherUpdateForm
    template_name = 'backoffice/teacher_form.html'
    context_object_name = 'teacher'
    success_message = _('Dados do professor salvos.')
    extra_context = {'domain_suffix': f'.{settings.SITE_DOMAIN}'}

    def form_valid(self, form):
        response = super().form_valid(form)
        if 'email' not in form.changed_data:
            return response
        if self.object.is_approved:
            send_teacher_approved_email(self.object, self.request)
            messages.info(
                self.request,
                gettext('Link de senha enviado ao novo e-mail.'),
            )
        elif self.object.is_awaiting_email:
            send_email_confirmation(self.object, self.request)
            messages.info(
                self.request,
                gettext('Link de confirmação enviado ao novo e-mail.'),
            )
        return response

    def get_success_url(self):
        return reverse('backoffice:teacher_detail', args=[self.object.pk])


class TeacherDetailView(PermissionRequiredMixin, DetailView):
    """Dos alunos, a administração só vê a quantidade."""

    permission_required = 'accounts.view_teacherprofile'
    template_name = 'backoffice/teacher_detail.html'
    context_object_name = 'teacher'
    queryset = TeacherProfile.objects.select_related('user').annotate(
        student_count=STUDENT_COUNT
    )

    def get_context_data(self, **kwargs):
        return super().get_context_data(
            page_url=build_tenant_url(self.request, self.object.subdomain),
            subscription=Subscription.objects.filter(
                teacher=self.object
            ).first(),
            charges=self.object.platform_charges.order_by('-due_date'),
            can_change_access=can_change_access(self.object),
            **kwargs,
        )


class TeacherSubdomainView(
    PermissionRequiredMixin, SuccessMessageMixin, UpdateView
):
    permission_required = 'accounts.change_teacherprofile'
    model = TeacherProfile
    form_class = SubdomainForm
    template_name = 'backoffice/teacher_subdomain.html'
    context_object_name = 'teacher'
    success_message = _('Endereço alterado.')
    extra_context = {'domain_suffix': f'.{settings.SITE_DOMAIN}'}

    def get_success_url(self):
        return reverse('backoffice:teacher_detail', args=[self.object.pk])


class TeacherApproveView(PermissionRequiredMixin, View):
    permission_required = 'accounts.change_teacherprofile'
    http_method_names = ['post']

    def post(self, request, pk):
        teacher = get_object_or_404(
            TeacherProfile.objects.awaiting_approval()
            | TeacherProfile.objects.filter(status=ApprovalStatus.REJECTED),
            pk=pk,
        )
        approve_teacher(teacher, request)
        messages.success(
            request,
            gettext('Professor aprovado. O e-mail foi enviado.'),
        )
        return redirect('backoffice:teacher_detail', pk=pk)


class TeacherRejectView(PermissionRequiredMixin, FormView):
    permission_required = 'accounts.change_teacherprofile'
    form_class = RejectionForm
    template_name = 'backoffice/teacher_reject.html'

    def get_teacher(self):
        return get_object_or_404(
            TeacherProfile.objects.awaiting_approval(), pk=self.kwargs['pk']
        )

    def get_context_data(self, **kwargs):
        return super().get_context_data(teacher=self.get_teacher(), **kwargs)

    def form_valid(self, form):
        reject_teacher(self.get_teacher(), form.cleaned_data['reason'])
        messages.success(
            self.request, gettext('Cadastro recusado. O e-mail foi enviado.')
        )
        return super().form_valid(form)

    def get_success_url(self):
        return reverse('backoffice:teacher_detail', args=[self.kwargs['pk']])


class TeacherResendLinkView(PermissionRequiredMixin, View):
    permission_required = 'accounts.change_teacherprofile'
    http_method_names = ['post']

    def post(self, request, pk):
        teacher = get_object_or_404(
            TeacherProfile.objects.awaiting_email()
            | TeacherProfile.objects.filter(status=ApprovalStatus.APPROVED),
            pk=pk,
        )
        if teacher.is_awaiting_email:
            send_email_confirmation(teacher, request)
            messages.success(
                request,
                gettext('Link de confirmação enviado novamente.'),
            )
        elif teacher.user.has_access:
            messages.info(request, gettext('Este professor já tem acesso.'))
        else:
            send_teacher_approved_email(teacher, request)
            messages.success(request, gettext('Link enviado novamente.'))
        return redirect('backoffice:teacher_detail', pk=pk)


class TeacherAccessMixin(PermissionRequiredMixin):
    """Conta de professor que já entrou no sistema, menos a da administração."""

    permission_required = 'accounts.change_teacherprofile'

    def get_teacher(self, is_active):
        teacher = get_object_or_404(
            TeacherProfile.objects.select_related('user'),
            pk=self.kwargs['pk'],
            status=ApprovalStatus.APPROVED,
            user__is_active=is_active,
        )
        if not can_change_access(teacher):
            raise Http404
        return teacher


class TeacherDeactivateView(TeacherAccessMixin, View):
    def get(self, request, pk):
        return render(
            request,
            'backoffice/teacher_deactivate.html',
            {'teacher': self.get_teacher(is_active=True)},
        )

    def post(self, request, pk):
        user = self.get_teacher(is_active=True).user
        user.is_active = False
        user.save()
        messages.success(request, gettext('Conta desativada.'))
        return redirect('backoffice:teacher_detail', pk=pk)


class TeacherActivateView(TeacherAccessMixin, View):
    http_method_names = ['post']

    def post(self, request, pk):
        user = self.get_teacher(is_active=False).user
        user.is_active = True
        user.save()
        messages.success(request, gettext('Conta reativada.'))
        return redirect('backoffice:teacher_detail', pk=pk)


class CatalogListView(PermissionRequiredMixin, ListView):
    """Lista simples da administração: nome, uso e situação."""

    template_name = 'backoffice/catalog_list.html'
    context_object_name = 'items'
    paginate_by = 20

    def get_queryset(self):
        self.query = self.request.GET.get('q', '').strip()
        return sorted(
            (
                item
                for item in super().get_queryset()
                if matches(self.query, item.name)
            ),
            key=lambda item: fold_text(item.name),
        )

    def get_context_data(self, **kwargs):
        return super().get_context_data(
            query=self.query,
            page_extra=urlencode({'q': self.query}),
            can_add=self.request.user.has_perm(self.add_permission),
            **kwargs,
        )


class ModalityListView(CatalogListView):
    permission_required = 'accounts.view_modality'
    add_permission = 'accounts.add_modality'
    queryset = Modality.objects.annotate(
        use_count=Count(
            'teachers', filter=Q(teachers__status=ApprovalStatus.APPROVED)
        )
    )
    extra_context = {
        'title': _('Modalidades'),
        'icon': 'tags',
        'new_label': _('Nova modalidade'),
        'use_label': _('Professores'),
        'status_labels': _('Ativa,Desativada'),
        'empty_title': _('Nenhuma modalidade cadastrada.'),
        'empty_text': _('Cada professor marca no perfil as que atende.'),
        'create_url': reverse_lazy('backoffice:modality_create'),
        'update_url_name': 'backoffice:modality_update',
    }


class ModalityCreateView(
    PermissionRequiredMixin, SuccessMessageMixin, CreateView
):
    permission_required = 'accounts.add_modality'
    model = Modality
    fields = ['name', 'is_active']
    template_name = 'backoffice/catalog_form.html'
    extra_context = {'item_label': 'modalidade'}
    success_url = reverse_lazy('backoffice:modality_list')
    success_message = _('Modalidade salva.')


class ModalityUpdateView(
    PermissionRequiredMixin, SuccessMessageMixin, UpdateView
):
    permission_required = 'accounts.change_modality'
    model = Modality
    fields = ['name', 'is_active']
    template_name = 'backoffice/catalog_form.html'
    extra_context = {'item_label': 'modalidade'}
    success_url = reverse_lazy('backoffice:modality_list')
    success_message = _('Modalidade salva.')


class ServiceModeListView(CatalogListView):
    permission_required = 'accounts.view_servicemode'
    add_permission = 'accounts.add_servicemode'
    queryset = ServiceMode.objects.annotate(
        use_count=Count(
            'teachers', filter=Q(teachers__status=ApprovalStatus.APPROVED)
        )
    )
    extra_context = {
        'title': _('Formas de atendimento'),
        'icon': 'laptop',
        'new_label': _('Nova forma de atendimento'),
        'use_label': _('Professores'),
        'status_labels': _('Ativa,Desativada'),
        'empty_title': _('Nenhuma forma de atendimento cadastrada.'),
        'empty_text': _('Cada professor marca no perfil as que atende.'),
        'create_url': reverse_lazy('backoffice:service_mode_create'),
        'update_url_name': 'backoffice:service_mode_update',
    }


class ServiceModeCreateView(
    PermissionRequiredMixin, SuccessMessageMixin, CreateView
):
    permission_required = 'accounts.add_servicemode'
    model = ServiceMode
    fields = ['name', 'is_active']
    template_name = 'backoffice/catalog_form.html'
    extra_context = {'item_label': _('forma de atendimento')}
    success_url = reverse_lazy('backoffice:service_mode_list')
    success_message = _('Forma de atendimento salva.')


class ServiceModeUpdateView(
    PermissionRequiredMixin, SuccessMessageMixin, UpdateView
):
    permission_required = 'accounts.change_servicemode'
    model = ServiceMode
    fields = ['name', 'is_active']
    template_name = 'backoffice/catalog_form.html'
    extra_context = {'item_label': _('forma de atendimento')}
    success_url = reverse_lazy('backoffice:service_mode_list')
    success_message = _('Forma de atendimento salva.')


class MuscleGroupListView(CatalogListView):
    permission_required = 'workouts.view_musclegroup'
    add_permission = 'workouts.add_musclegroup'
    # Só a biblioteca comum: os exercícios dos professores ficam de fora.
    queryset = MuscleGroup.objects.annotate(
        use_count=Count('exercises', filter=Q(exercises__teacher=None))
    )
    extra_context = {
        'title': _('Grupos musculares'),
        'icon': 'person-arms-up',
        'new_label': _('Novo grupo muscular'),
        'use_label': _('Exercícios'),
        'status_labels': _('Ativo,Desativado'),
        'empty_title': _('Nenhum grupo muscular cadastrado.'),
        'empty_text': _('Todo exercício precisa de um grupo muscular.'),
        'create_url': reverse_lazy('backoffice:muscle_group_create'),
        'update_url_name': 'backoffice:muscle_group_update',
    }


class MuscleGroupCreateView(
    PermissionRequiredMixin, SuccessMessageMixin, CreateView
):
    permission_required = 'workouts.add_musclegroup'
    model = MuscleGroup
    fields = ['name', 'is_active']
    template_name = 'backoffice/muscle_group_form.html'
    success_url = reverse_lazy('backoffice:muscle_group_list')
    success_message = _('Grupo muscular salvo.')


class MuscleGroupUpdateView(
    PermissionRequiredMixin, SuccessMessageMixin, UpdateView
):
    permission_required = 'workouts.change_musclegroup'
    model = MuscleGroup
    fields = ['name', 'is_active']
    template_name = 'backoffice/muscle_group_form.html'
    success_url = reverse_lazy('backoffice:muscle_group_list')
    success_message = _('Grupo muscular salvo.')


class LibraryExerciseMixin(PermissionRequiredMixin):
    """Só a biblioteca comum; os exercícios dos professores ficam de fora."""

    queryset = Exercise.objects.filter(teacher=None)


class ExerciseListView(ExerciseFilterMixin, LibraryExerciseMixin, ListView):
    permission_required = 'workouts.view_exercise'
    template_name = 'backoffice/exercise_list.html'


class ExerciseCreateView(
    LibraryExerciseMixin, SuccessMessageMixin, CreateView
):
    permission_required = 'workouts.add_exercise'
    form_class = ExerciseForm
    template_name = 'backoffice/exercise_form.html'
    success_url = reverse_lazy('backoffice:exercise_list')
    success_message = _('Exercício salvo.')


class ExerciseUpdateView(
    LibraryExerciseMixin, SuccessMessageMixin, UpdateView
):
    permission_required = 'workouts.change_exercise'
    form_class = ExerciseForm
    template_name = 'backoffice/exercise_form.html'
    success_url = reverse_lazy('backoffice:exercise_list')
    success_message = _('Exercício salvo.')
