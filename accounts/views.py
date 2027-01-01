from urllib.parse import urlencode

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.views import PasswordResetConfirmView
from django.db import transaction
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.views.generic import (
    CreateView,
    DetailView,
    FormView,
    ListView,
    TemplateView,
    View,
)

from backoffice.summary import build_summary
from core.enums import Role
from core.mixins import TeacherRequiredMixin
from core.navigation import build_navigation, get_current_area
from core.subdomains import build_site_url, build_tenant_url
from core.text import fold_text, matches, only_digits

from .forms import (
    RejectionForm,
    StudentCreateForm,
    StudentSignupForm,
    TeacherProfileForm,
    TeacherRequestForm,
    TeacherSignupForm,
    UserPhotoForm,
)
from .models import LinkStatus, TeacherProfile, TeacherStudent
from .services import (
    answer_invite,
    approve_student,
    invite_student,
    reject_student,
    send_student_approved_email,
    suggest_subdomain,
)
from .summary import build_teacher_summary


class DashboardView(LoginRequiredMixin, TemplateView):
    """Início da área interna, conforme a área em uso."""

    template_name = 'dashboard.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        area = get_current_area(self.request)
        context['area'] = area
        context['invites'] = (
            TeacherStudent.objects.filter(student__user=self.request.user)
            .open_invites()
            .select_related('teacher__user', 'modality')
        )
        if area == Role.TEACHER:
            requests = (
                TeacherStudent.objects.for_teacher(
                    self.request.user.teacher_profile
                )
                .pending_requests()
                .select_related('student__user', 'modality')
                .order_by('pk')
            )
            context['requests_count'] = requests.count()
            context['requests'] = requests[:5]
            context['teacher_summary'] = build_teacher_summary(
                self.request.user.teacher_profile, context['requests_count']
            )
        else:
            # O primeiro item é o próprio Início.
            context['shortcuts'] = build_navigation(self.request)['main'][1:]
        if area == Role.PLATFORM_ADMIN:
            context['summary'] = build_summary()
        return context


class TeacherSignupView(CreateView):
    """Link geral de cadastro do professor."""

    form_class = TeacherSignupForm
    template_name = 'accounts/teacher_signup.html'
    extra_context = {'domain_suffix': f'.{settings.SITE_DOMAIN}'}
    success_url = reverse_lazy('teacher_signup_done')

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            return redirect('teacher_request')
        return super().dispatch(request, *args, **kwargs)


class TeacherRequestView(LoginRequiredMixin, CreateView):
    """Quem já tem conta pede para ser professor."""

    form_class = TeacherRequestForm
    template_name = 'accounts/teacher_request.html'
    extra_context = {'domain_suffix': f'.{settings.SITE_DOMAIN}'}
    success_url = reverse_lazy('dashboard')

    def dispatch(self, request, *args, **kwargs):
        if hasattr(request.user, 'teacher_profile'):
            return redirect('dashboard')
        return super().dispatch(request, *args, **kwargs)

    def get_initial(self):
        return {'subdomain': suggest_subdomain(self.request.user.name)}

    def form_valid(self, form):
        form.instance.user = self.request.user
        messages.success(self.request, 'Pedido enviado para aprovação.')
        return super().form_valid(form)


class PasswordCreateView(PasswordResetConfirmView):
    """Primeira senha, criada pelo link enviado na aprovação."""

    template_name = 'accounts/password_create.html'
    post_reset_login = True

    def get_success_url(self):
        # A tela de perfil do aluno ainda não existe.
        if get_current_area(self.request) == Role.TEACHER:
            return reverse('profile_edit')
        return reverse('dashboard')


class ProfileEditView(TeacherRequiredMixin, View):
    def get(self, request):
        return self.render_forms(
            UserPhotoForm(instance=request.user),
            TeacherProfileForm(instance=self.teacher),
        )

    def post(self, request):
        photo_form = UserPhotoForm(
            request.POST, request.FILES, instance=request.user
        )
        profile_form = TeacherProfileForm(request.POST, instance=self.teacher)
        # Valida os dois para mostrar todos os erros de uma vez.
        if not all([photo_form.is_valid(), profile_form.is_valid()]):
            return self.render_forms(photo_form, profile_form)
        with transaction.atomic():
            photo_form.save()
            profile_form.save()
        messages.success(request, 'Perfil salvo.')
        return redirect('profile_edit')

    def render_forms(self, photo_form, profile_form):
        return render(
            self.request,
            'accounts/profile_edit.html',
            {
                'photo_form': photo_form,
                'profile_form': profile_form,
                'page_url': build_tenant_url(
                    self.request, self.teacher.subdomain
                ),
            },
        )


class StudentLinkMixin(TeacherRequiredMixin):
    """Limita os vínculos ao professor logado."""

    def get_links(self):
        return TeacherStudent.objects.for_teacher(self.teacher).select_related(
            'teacher__user', 'student__user', 'modality'
        )

    def get_link(self, **filters):
        return get_object_or_404(
            self.get_links(), pk=self.kwargs['pk'], **filters
        )


class StudentListView(StudentLinkMixin, ListView):
    """Pedidos no topo e, abaixo, os alunos ativos."""

    template_name = 'accounts/student_list.html'
    context_object_name = 'links'
    paginate_by = 20

    def get_queryset(self):
        self.query = self.request.GET.get('q', '').strip()
        links = self.get_links().filter(status=LinkStatus.APPROVED)
        return sorted(
            (link for link in links if self.is_match(link)),
            key=lambda link: (fold_text(str(link.student)), link.pk),
        )

    def is_match(self, link):
        user = link.student.user
        return matches(
            self.query,
            user.name,
            user.email,
            user.phone,
            only_digits(user.phone),
            link.modality.name,
        )

    def get_context_data(self, **kwargs):
        links = self.get_links()
        return super().get_context_data(
            query=self.query,
            page_extra=urlencode({'q': self.query}),
            requests=links.pending_requests().order_by('pk'),
            rejected_count=links.rejected_requests().count(),
            invites=links.unaccepted_invites().order_by('pk'),
            **kwargs,
        )


class StudentCreateView(TeacherRequiredMixin, CreateView):
    """Aluno novo já sai aprovado; quem já tem conta recebe um convite."""

    form_class = StudentCreateForm
    template_name = 'accounts/student_form.html'

    def get_form_kwargs(self):
        return {**super().get_form_kwargs(), 'teacher': self.teacher}

    def get_context_data(self, **kwargs):
        return super().get_context_data(
            has_modalities=self.teacher.modalities.filter(
                is_active=True
            ).exists(),
            **kwargs,
        )

    def form_valid(self, form):
        with transaction.atomic():
            link = form.save()
            if form.existing_user:
                invite_student(link, self.request)
                text = 'Esta pessoa já tem conta. O convite foi enviado.'
            else:
                approve_student(link, self.request)
                text = (
                    'Aluno cadastrado. O link para criar a senha foi enviado.'
                )
        messages.success(self.request, text)
        return redirect('students')


class InviteAnswerView(LoginRequiredMixin, View):
    """O aluno aceita ou recusa o convite de um professor."""

    http_method_names = ['post']

    def post(self, request, pk):
        link = get_object_or_404(
            TeacherStudent.objects.filter(
                student__user=request.user
            ).open_invites(),
            pk=pk,
        )
        answer = request.POST.get('answer')
        if answer not in ('accept', 'reject'):
            raise Http404
        accepted = answer == 'accept'
        answer_invite(link, accepted)
        messages.success(
            request,
            f'{link.teacher} agora é seu professor.'
            if accepted
            else 'Convite recusado.',
        )
        return redirect('dashboard')


class StudentRejectedListView(StudentLinkMixin, ListView):
    template_name = 'accounts/student_rejected_list.html'
    context_object_name = 'links'
    paginate_by = 20

    def get_queryset(self):
        return self.get_links().rejected_requests().order_by('-pk')


class StudentDetailView(StudentLinkMixin, DetailView):
    template_name = 'accounts/student_detail.html'
    context_object_name = 'link'

    def get_object(self):
        # Sem o aceite, o professor não vê os dados de quem já tinha conta.
        invites = self.get_links().unaccepted_invites()
        return get_object_or_404(
            self.get_links().exclude(pk__in=invites.values('pk')),
            pk=self.kwargs['pk'],
        )

    def get_context_data(self, **kwargs):
        return super().get_context_data(
            workouts=self.object.workouts.order_by('-start_date'), **kwargs
        )


class StudentApproveView(StudentLinkMixin, View):
    http_method_names = ['post']

    def post(self, request, pk):
        link = self.get_link()
        if link.can_be_approved:
            approve_student(link, request)
            messages.success(
                request, f'{link.student} aprovado. O e-mail foi enviado.'
            )
        else:
            messages.info(request, 'Este pedido já foi respondido.')
        return redirect('students')


class StudentRejectView(StudentLinkMixin, FormView):
    form_class = RejectionForm
    template_name = 'accounts/student_reject.html'
    success_url = reverse_lazy('students')

    def get_form_kwargs(self):
        # Vários formulários podem ficar abertos na lista ao mesmo tempo.
        return {
            **super().get_form_kwargs(),
            'auto_id': f'id_{self.kwargs["pk"]}_%s',
        }

    def get_context_data(self, **kwargs):
        return super().get_context_data(
            link=get_object_or_404(
                self.get_links().pending_requests(), pk=self.kwargs['pk']
            ),
            **kwargs,
        )

    def form_valid(self, form):
        link = self.get_link()
        if link.status == LinkStatus.PENDING and link.can_be_approved:
            reject_student(link, form.cleaned_data['reason'])
            messages.success(
                self.request,
                f'Pedido de {link.student} recusado. O e-mail foi enviado.',
            )
        else:
            messages.info(self.request, 'Este pedido já foi respondido.')
        return super().form_valid(form)


class StudentResendLinkView(StudentLinkMixin, View):
    http_method_names = ['post']

    def post(self, request, pk):
        link = self.get_link(status=LinkStatus.APPROVED)
        if link.student.user.has_usable_password():
            messages.info(request, 'Este aluno já criou a senha.')
        else:
            send_student_approved_email(link, request)
            messages.success(request, 'Link enviado novamente.')
        return redirect('student_detail', pk=pk)


class TeacherChoiceView(ListView):
    """O aluno sem professor escolhe um antes de se cadastrar."""

    queryset = TeacherProfile.objects.published().order_by('user__name', 'pk')
    template_name = 'accounts/teacher_choice.html'
    context_object_name = 'teachers'
    paginate_by = 20

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        for teacher in context['teachers']:
            teacher.signup_url = build_tenant_url(
                self.request, teacher.subdomain, 'student_signup'
            )
        return context


class TenantPageMixin:
    """Tela pública do subdomínio; só abre para professor aprovado."""

    def setup(self, request, *args, **kwargs):
        super().setup(request, *args, **kwargs)
        self.teacher = get_object_or_404(
            TeacherProfile.objects.published(), subdomain=request.subdomain
        )


class TeacherPageView(TenantPageMixin, DetailView):
    template_name = 'accounts/teacher_page.html'
    context_object_name = 'teacher'

    def get_object(self):
        return self.teacher

    def get_context_data(self, **kwargs):
        links = [
            (TeacherProfile._meta.get_field(name).verbose_name, url)
            for name in ['instagram', 'youtube', 'tiktok', 'facebook']
            if (url := getattr(self.object, name))
        ]
        return super().get_context_data(
            modalities=self.object.modalities.filter(is_active=True),
            social_links=links,
            **kwargs,
        )


class StudentSignupView(TenantPageMixin, CreateView):
    """Cadastro do aluno, já ligado ao professor do endereço."""

    form_class = StudentSignupForm
    template_name = 'accounts/student_signup.html'
    success_url = reverse_lazy('student_signup_done')

    def get_form_kwargs(self):
        return {**super().get_form_kwargs(), 'teacher': self.teacher}

    def get_context_data(self, **kwargs):
        return super().get_context_data(
            teacher=self.teacher,
            has_modalities=self.teacher.modalities.filter(
                is_active=True
            ).exists(),
            login_url=build_site_url(self.request, 'login'),
            teacher_choice_url=build_site_url(self.request, 'teacher_choice'),
            **kwargs,
        )


class StudentSignupDoneView(TenantPageMixin, TemplateView):
    template_name = 'accounts/student_signup_done.html'

    def get_context_data(self, **kwargs):
        return super().get_context_data(teacher=self.teacher, **kwargs)
