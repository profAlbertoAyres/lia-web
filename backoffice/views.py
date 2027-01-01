from django.conf import settings
from django.contrib import messages
from django.contrib.auth.mixins import PermissionRequiredMixin
from django.contrib.messages.views import SuccessMessageMixin
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse, reverse_lazy
from django.views.generic import (
    CreateView,
    DetailView,
    FormView,
    ListView,
    UpdateView,
    View,
)

from accounts.forms import RejectionForm, SubdomainForm
from accounts.models import ApprovalStatus, LinkStatus, Modality, TeacherProfile
from accounts.services import (
    approve_teacher,
    reject_teacher,
    send_teacher_approved_email,
)
from core.subdomains import build_tenant_url
from workouts.forms import ExerciseForm
from workouts.models import Exercise, MuscleGroup
from workouts.views import ExerciseFilterMixin


class TeacherListView(PermissionRequiredMixin, ListView):
    permission_required = 'accounts.view_teacherprofile'
    template_name = 'backoffice/teacher_list.html'
    context_object_name = 'teachers'
    paginate_by = 20

    def get_queryset(self):
        self.status = self.request.GET.get('status')
        if self.status not in ApprovalStatus.values:
            self.status = ApprovalStatus.PENDING
        return (
            TeacherProfile.objects.filter(status=self.status)
            .select_related('user')
            .order_by('user__name', 'pk')
        )

    def get_context_data(self, **kwargs):
        return super().get_context_data(
            status=self.status,
            tabs=[
                (ApprovalStatus.PENDING, 'Pendentes'),
                (ApprovalStatus.APPROVED, 'Aprovados'),
                (ApprovalStatus.REJECTED, 'Recusados'),
            ],
            **kwargs,
        )


class TeacherDetailView(PermissionRequiredMixin, DetailView):
    """Dos alunos, a administração só vê a quantidade."""

    permission_required = 'accounts.view_teacherprofile'
    template_name = 'backoffice/teacher_detail.html'
    context_object_name = 'teacher'
    queryset = TeacherProfile.objects.select_related('user').annotate(
        student_count=Count(
            'student_links',
            filter=Q(student_links__status=LinkStatus.APPROVED),
        )
    )

    def get_context_data(self, **kwargs):
        return super().get_context_data(
            page_url=build_tenant_url(self.request, self.object.subdomain),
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
    success_message = 'Endereço alterado.'
    extra_context = {'domain_suffix': f'.{settings.SITE_DOMAIN}'}

    def get_success_url(self):
        return reverse('backoffice:teacher_detail', args=[self.object.pk])


class TeacherApproveView(PermissionRequiredMixin, View):
    permission_required = 'accounts.change_teacherprofile'
    http_method_names = ['post']

    def post(self, request, pk):
        teacher = get_object_or_404(
            TeacherProfile.objects.exclude(status=ApprovalStatus.APPROVED),
            pk=pk,
        )
        approve_teacher(teacher, request)
        messages.success(request, 'Professor aprovado. O e-mail foi enviado.')
        return redirect('backoffice:teacher_detail', pk=pk)


class TeacherRejectView(PermissionRequiredMixin, FormView):
    permission_required = 'accounts.change_teacherprofile'
    form_class = RejectionForm
    template_name = 'backoffice/teacher_reject.html'

    def get_teacher(self):
        return get_object_or_404(
            TeacherProfile, pk=self.kwargs['pk'], status=ApprovalStatus.PENDING
        )

    def get_context_data(self, **kwargs):
        return super().get_context_data(teacher=self.get_teacher(), **kwargs)

    def form_valid(self, form):
        reject_teacher(self.get_teacher(), form.cleaned_data['reason'])
        messages.success(
            self.request, 'Cadastro recusado. O e-mail foi enviado.'
        )
        return super().form_valid(form)

    def get_success_url(self):
        return reverse('backoffice:teacher_detail', args=[self.kwargs['pk']])


class TeacherResendLinkView(PermissionRequiredMixin, View):
    permission_required = 'accounts.change_teacherprofile'
    http_method_names = ['post']

    def post(self, request, pk):
        teacher = get_object_or_404(
            TeacherProfile, pk=pk, status=ApprovalStatus.APPROVED
        )
        if teacher.user.has_usable_password():
            messages.info(request, 'Este professor já criou a senha.')
        else:
            send_teacher_approved_email(teacher, request)
            messages.success(request, 'Link enviado novamente.')
        return redirect('backoffice:teacher_detail', pk=pk)


class ModalityListView(PermissionRequiredMixin, ListView):
    permission_required = 'accounts.view_modality'
    model = Modality
    template_name = 'backoffice/modality_list.html'
    context_object_name = 'modalities'


class ModalityCreateView(
    PermissionRequiredMixin, SuccessMessageMixin, CreateView
):
    permission_required = 'accounts.add_modality'
    model = Modality
    fields = ['name', 'is_active']
    template_name = 'backoffice/modality_form.html'
    success_url = reverse_lazy('backoffice:modality_list')
    success_message = 'Modalidade salva.'


class ModalityUpdateView(
    PermissionRequiredMixin, SuccessMessageMixin, UpdateView
):
    permission_required = 'accounts.change_modality'
    model = Modality
    fields = ['name', 'is_active']
    template_name = 'backoffice/modality_form.html'
    success_url = reverse_lazy('backoffice:modality_list')
    success_message = 'Modalidade salva.'


class MuscleGroupListView(PermissionRequiredMixin, ListView):
    permission_required = 'workouts.view_musclegroup'
    model = MuscleGroup
    template_name = 'backoffice/muscle_group_list.html'
    context_object_name = 'muscle_groups'


class MuscleGroupCreateView(
    PermissionRequiredMixin, SuccessMessageMixin, CreateView
):
    permission_required = 'workouts.add_musclegroup'
    model = MuscleGroup
    fields = ['name', 'is_active']
    template_name = 'backoffice/muscle_group_form.html'
    success_url = reverse_lazy('backoffice:muscle_group_list')
    success_message = 'Grupo muscular salvo.'


class MuscleGroupUpdateView(
    PermissionRequiredMixin, SuccessMessageMixin, UpdateView
):
    permission_required = 'workouts.change_musclegroup'
    model = MuscleGroup
    fields = ['name', 'is_active']
    template_name = 'backoffice/muscle_group_form.html'
    success_url = reverse_lazy('backoffice:muscle_group_list')
    success_message = 'Grupo muscular salvo.'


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
    success_message = 'Exercício salvo.'


class ExerciseUpdateView(
    LibraryExerciseMixin, SuccessMessageMixin, UpdateView
):
    permission_required = 'workouts.change_exercise'
    form_class = ExerciseForm
    template_name = 'backoffice/exercise_form.html'
    success_url = reverse_lazy('backoffice:exercise_list')
    success_message = 'Exercício salvo.'
