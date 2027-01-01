from itertools import groupby
from urllib.parse import urlencode

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.views import (
    LoginView,
    PasswordChangeView,
    PasswordResetConfirmView,
    PasswordResetView,
)
from django.contrib.messages.views import SuccessMessageMixin
from django.core.exceptions import NON_FIELD_ERRORS
from django.db import transaction
from django.db.models import Prefetch
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.utils.translation import gettext
from django.utils.translation import gettext_lazy as _
from django.views.generic import (
    CreateView,
    DetailView,
    FormView,
    ListView,
    TemplateView,
    UpdateView,
    View,
)

from backoffice.services import notify_platform_charges
from backoffice.summary import build_summary
from billing.models import Charge, get_plan
from billing.services import notify_student_charges, notify_teacher_charges
from core.captcha import CaptchaMixin
from core.enums import Role
from core.mixins import StudentRequiredMixin, TeacherRequiredMixin
from core.navigation import build_navigation, get_current_area
from core.subdomains import build_site_url, build_tenant_url
from core.text import fold_text, matches
from core.views import RecordSearchView
from scheduling.models import Lesson, LessonStatus, get_lesson_minutes
from scheduling.services import create_fixed_lessons
from workouts.models import WorkoutSession
from workouts.reminders import get_expiring_workouts, notify_workout_ends

from .forms import (
    AccountForm,
    EmailChangeForm,
    EmailConfirmationResendForm,
    InviteRejectionForm,
    LoginForm,
    PasswordRecoveryForm,
    PersonForm,
    RejectionForm,
    SignupEmailForm,
    StudentCreateForm,
    StudentRegisterForm,
    StudentSignupForm,
    TeacherLinkForm,
    TeacherProfileForm,
    TeacherPublicSignupForm,
    TeacherRequestForm,
)
from .google import GoogleSignupMixin
from .models import (
    ApprovalStatus,
    LinkStatus,
    Modality,
    ServiceMode,
    StudentProfile,
    TeacherProfile,
    TeacherStudent,
    User,
)
from .services import (
    answer_invite,
    approve_student,
    change_email,
    confirm_student,
    confirm_teacher_email,
    confirm_with_google,
    count_password_reset,
    count_wrong_password,
    delete_unconfirmed_signups,
    end_link,
    get_teacher_to_confirm,
    get_unconfirmed_students,
    invite_student,
    is_login_blocked,
    is_signup_only,
    notify_request,
    read_email_change_token,
    reject_student,
    request_teacher,
    send_email_change_link,
    send_email_confirmation,
    send_student_approved_email,
    send_student_signup_link,
    student_signup_token,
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
            .select_related('teacher__user', 'modality', 'service_mode')
        )
        if area == Role.TEACHER:
            requests = (
                TeacherStudent.objects.for_teacher(
                    self.request.user.teacher_profile
                )
                .pending_requests()
                .select_related('student__user', 'modality', 'service_mode')
                .order_by('pk')
            )
            notify_workout_ends(self.request.user.teacher_profile)
            context['expiring_workouts'] = get_expiring_workouts(
                self.request.user.teacher_profile
            )[:5]
            context['requests_count'] = requests.count()
            notify_teacher_charges(self.request.user.teacher_profile)
            notify_platform_charges(self.request.user.teacher_profile)
            context['overdue_charges'] = (
                Charge.objects.for_teacher(self.request.user.teacher_profile)
                .overdue()
                .select_related('link__student__user')[:5]
            )
            unbilled = (
                TeacherStudent.objects.active_for(
                    self.request.user.teacher_profile
                )
                .filter(billing_plan=None)
                .select_related('student__user', 'interest_plan')
                .order_by('-pk')
            )
            context['unbilled_count'] = unbilled.count()
            context['unbilled_links'] = unbilled[:3]
            context['lessons_today'] = self.get_lessons_today(
                self.request.user.teacher_profile
            )
            context['requests'] = requests[:5]
            context['teacher_summary'] = build_teacher_summary(
                self.request.user.teacher_profile, context['requests_count']
            )
        else:
            if area == Role.STUDENT:
                student = self.request.user.student_profile
                notify_student_charges(student)
                context['needs_teacher'] = not student.has_teacher
            # O primeiro item é o próprio Início.
            context['shortcuts'] = build_navigation(self.request)['main'][1:]
        if area == Role.PLATFORM_ADMIN:
            context['summary'] = build_summary()
        return context

    def get_lessons_today(self, teacher):
        create_fixed_lessons(teacher)
        return (
            Lesson.objects.for_teacher(teacher)
            .on_date(timezone.localdate())
            .filter(status__in=[LessonStatus.CONFIRMED, LessonStatus.MISSED])
            .select_related('link__teacher__user', 'link__student__user')
        )


class AccountLoginView(LoginView):
    """Login com limite de senhas erradas por hora."""

    authentication_form = LoginForm
    extra_context = {'google_enabled': bool(settings.GOOGLE_CLIENT_ID)}

    def post(self, request, *args, **kwargs):
        if is_login_blocked(request.POST.get('username', ''), request):
            messages.warning(
                request,
                gettext(
                    'Houve muitas senhas erradas em pouco tempo. '
                    'Tente de novo daqui a uma hora.'
                ),
            )
            return redirect(request.get_full_path())
        return super().post(request, *args, **kwargs)

    def form_invalid(self, form):
        if form.has_error(NON_FIELD_ERRORS, 'invalid_login'):
            count_wrong_password(form.cleaned_data['username'], self.request)
        return super().form_invalid(form)


class PasswordRecoveryView(CaptchaMixin, PasswordResetView):
    form_class = PasswordRecoveryForm

    def form_valid(self, form):
        if not count_password_reset(form.cleaned_data['email'], self.request):
            form.add_error(
                None,
                gettext(
                    'Houve muitos pedidos em pouco tempo. '
                    'Tente de novo daqui a uma hora.'
                ),
            )
            return self.form_invalid(form)
        return super().form_valid(form)


class SignupCleanupMixin:
    """Antes de validar, libera e-mails e endereços não confirmados."""

    def post(self, request, *args, **kwargs):
        delete_unconfirmed_signups()
        return super().post(request, *args, **kwargs)


class FieldCheckMixin:
    """Confere um campo antes do envio, sem gravar nada.

    O htmx envia o formulário ao sair do campo e troca só ele na tela
    (includes/checked_field.html).
    """

    object = None

    def post(self, request, *args, **kwargs):
        if 'HX-Request' not in request.headers:
            return super().post(request, *args, **kwargs)
        return self.render_to_response(
            self.get_context_data(form=self.get_form())
        )


class TeacherSignupView(
    SignupCleanupMixin,
    FieldCheckMixin,
    CaptchaMixin,
    GoogleSignupMixin,
    CreateView,
):
    """Link geral de cadastro do professor."""

    form_class = TeacherPublicSignupForm
    template_name = 'accounts/teacher_signup.html'
    extra_context = {'domain_suffix': f'.{settings.SITE_DOMAIN}'}
    success_url = reverse_lazy('teacher_signup_done')

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            return redirect('teacher_request')
        return super().dispatch(request, *args, **kwargs)

    def get_form(self, form_class=None):
        form = super().get_form(form_class)
        # O bootstrap_field não aplica o exemplo em campo de telefone.
        form.fields['phone'].widget.attrs['placeholder'] = '(11) 98765-4321'
        return form

    def form_valid(self, form):
        response = super().form_valid(form)
        if self.google:
            confirm_teacher_email(self.object.teacher_profile)
            self.forget_google()
            return redirect('teacher_email_confirmed')
        send_email_confirmation(self.object.teacher_profile, self.request)
        self.request.session[TeacherFlow.session_key] = self.object.pk
        return response


class TeacherFlow:
    """O que muda na confirmação de e-mail do professor."""

    session_key = 'signup_teacher_user'
    urls = {
        'signup_url': reverse_lazy('teacher_signup'),
        'done_url': reverse_lazy('teacher_signup_done'),
        'email_url': reverse_lazy('teacher_signup_email'),
        'resend_url': reverse_lazy('teacher_email_resend'),
    }

    def get_awaiting(self):
        return User.objects.filter(
            teacher_profile__in=TeacherProfile.objects.awaiting_email()
        )

    def can_fix_email(self, user):
        return is_signup_only(user)

    def send_link(self, user):
        send_email_confirmation(user.teacher_profile, self.request)


class StudentFlow:
    """O que muda na confirmação de e-mail do aluno."""

    session_key = 'signup_student_user'
    urls = {
        'signup_url': reverse_lazy('student_register'),
        'done_url': reverse_lazy('student_register_done'),
        'email_url': reverse_lazy('student_register_email'),
        'resend_url': reverse_lazy('student_resend'),
        'is_student': True,
    }

    def get_awaiting(self):
        return get_unconfirmed_students()

    def can_fix_email(self, user):
        return True

    def send_link(self, user):
        send_student_signup_link(user, self.request)


class SignupFlowMixin:
    """Telas da confirmação de e-mail, iguais para professor e aluno."""

    def get_signup_user(self):
        """Cadastro feito neste navegador, ainda sem confirmação."""
        return (
            self.get_awaiting()
            .filter(pk=self.request.session.get(self.session_key))
            .first()
        )

    def get_success_url(self):
        return str(self.urls['done_url'])

    def get_context_data(self, **kwargs):
        return super().get_context_data(**self.urls, **kwargs)


class SignupDoneView(SignupFlowMixin, TemplateView):
    template_name = 'accounts/signup_done.html'

    def get_context_data(self, **kwargs):
        user = self.get_signup_user()
        return super().get_context_data(
            email=user.email if user else None, **kwargs
        )


class SignupEmailView(SignupFlowMixin, FieldCheckMixin, UpdateView):
    """Corrige o e-mail digitado errado e envia o link ao novo."""

    form_class = SignupEmailForm
    template_name = 'accounts/signup_email.html'
    context_object_name = 'signup_user'

    def dispatch(self, request, *args, **kwargs):
        delete_unconfirmed_signups()
        self.object = self.get_signup_user()
        if self.object is None:
            return redirect(self.get_success_url())
        if not self.can_fix_email(self.object):
            messages.error(
                request,
                gettext('Este cadastro não permite mais corrigir o e-mail.'),
            )
            return redirect(self.get_success_url())
        return super().dispatch(request, *args, **kwargs)

    def get_object(self):
        return self.object

    def form_valid(self, form):
        response = super().form_valid(form)
        self.send_link(self.object)
        messages.success(
            self.request,
            gettext('Enviamos o link ao e-mail informado.'),
        )
        return response


class SignupResendView(SignupFlowMixin, CaptchaMixin, FormView):
    """Não diz se o e-mail tem cadastro, como na recuperação de senha."""

    form_class = EmailConfirmationResendForm
    template_name = 'accounts/signup_resend.html'

    def form_valid(self, form):
        user = (
            self.get_awaiting()
            .filter(email=form.cleaned_data['email'])
            .first()
        )
        if user:
            self.send_link(user)
        messages.success(
            self.request,
            gettext(
                'Se houver um cadastro aguardando confirmação com este e-mail, '
                'o link foi enviado de novo.'
            ),
        )
        return super().form_valid(form)


class TeacherSignupDoneView(TeacherFlow, SignupDoneView):
    pass


class TeacherSignupEmailView(TeacherFlow, SignupEmailView):
    pass


class EmailConfirmationResendView(TeacherFlow, SignupResendView):
    pass


class StudentRegisterDoneView(StudentFlow, SignupDoneView):
    pass


class StudentRegisterEmailView(StudentFlow, SignupEmailView):
    pass


class StudentResendView(StudentFlow, SignupResendView):
    pass


class StudentRegisterView(
    SignupCleanupMixin,
    FieldCheckMixin,
    CaptchaMixin,
    GoogleSignupMixin,
    CreateView,
):
    """Cadastro do aluno por conta própria, sem escolher professor."""

    form_class = StudentRegisterForm
    template_name = 'accounts/student_register.html'
    success_url = reverse_lazy('student_register_done')

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            return redirect('dashboard')
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        response = super().form_valid(form)
        if self.google:
            confirm_with_google(self.object, self.google['id'])
            self.forget_google()
            login(self.request, self.object)
            return redirect('student_welcome')
        send_student_signup_link(self.object, self.request)
        self.request.session[StudentFlow.session_key] = self.object.pk
        return response


class TeacherEmailConfirmView(View):
    """Abre pelo link; o e-mail só é confirmado pelo botão."""

    def get(self, request, uidb64, token):
        return self.render_page(get_teacher_to_confirm(uidb64, token))

    def post(self, request, uidb64, token):
        teacher = get_teacher_to_confirm(uidb64, token)
        if teacher is None:
            return self.render_page(None)
        confirm_teacher_email(teacher)
        return redirect('teacher_email_confirmed')

    def render_page(self, teacher):
        return render(
            self.request,
            'accounts/teacher_email_confirm.html',
            {'teacher': teacher},
        )


class TeacherRequestView(LoginRequiredMixin, SignupCleanupMixin, CreateView):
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
        # Quem já entra na conta provou o e-mail ao criar a senha.
        form.instance.email_confirmed_at = timezone.now()
        messages.success(
            self.request,
            gettext('Pedido enviado para aprovação.'),
        )
        return super().form_valid(form)


class PasswordCreateView(PasswordResetConfirmView):
    """Primeira senha, criada pelo link enviado na aprovação."""

    template_name = 'accounts/password_create.html'
    post_reset_login = True

    def get_success_url(self):
        if get_current_area(self.request) == Role.TEACHER:
            return reverse('profile_edit')
        return reverse('account_edit')


class StudentConfirmView(PasswordCreateView):
    """Link do cadastro por conta própria: criar a senha confirma o e-mail."""

    token_generator = student_signup_token
    success_url = reverse_lazy('student_welcome')
    extra_context = {'resend_url': reverse_lazy('student_resend')}

    def get_success_url(self):
        return str(self.success_url)

    @transaction.atomic
    def form_valid(self, form):
        confirm_student(self.user)
        return super().form_valid(form)


class StudentWelcomeView(StudentRequiredMixin, TemplateView):
    """Depois de criar a senha, pergunta se a pessoa quer um professor."""

    template_name = 'accounts/student_welcome.html'


class AccountEditView(LoginRequiredMixin, SuccessMessageMixin, UpdateView):
    """Dados pessoais e foto do aluno e da administração."""

    form_class = AccountForm
    template_name = 'accounts/account_edit.html'
    success_url = reverse_lazy('account_edit')
    success_message = _('Perfil salvo.')

    def get_object(self):
        # Cópia própria: com erro, o topo da tela continua com os dados salvos.
        return User.objects.get(pk=self.request.user.pk)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        # Com nome próprio, a conta em edição trocaria o `user` da tela.
        context['user'] = self.request.user
        return context


class CurrentPasswordMixin(LoginRequiredMixin):
    """A tela pede a senha atual: quem só usa o Google cria uma antes."""

    def dispatch(self, request, *args, **kwargs):
        user = request.user
        if user.is_authenticated and not user.has_usable_password():
            messages.info(
                request,
                gettext(
                    'Você entra com o Google e ainda não tem senha. '
                    'Peça o link para criar uma e depois volte aqui.'
                ),
            )
            return redirect('password_reset')
        return super().dispatch(request, *args, **kwargs)


class AccountPasswordChangeView(CurrentPasswordMixin, PasswordChangeView):
    pass


class EmailChangeView(CurrentPasswordMixin, FormView):
    form_class = EmailChangeForm
    template_name = 'accounts/email_change.html'
    success_url = reverse_lazy('dashboard')

    def get_form_kwargs(self):
        return {**super().get_form_kwargs(), 'user': self.request.user}

    def form_valid(self, form):
        email = form.cleaned_data['email']
        send_email_change_link(self.request.user, email, self.request)
        messages.success(
            self.request,
            gettext(
                'Enviamos um link para %(email)s. Abra para confirmar.'
            )
            % {'email': email},
        )
        return super().form_valid(form)


class EmailConfirmView(View):
    """Abre pelo link; a troca só acontece ao confirmar."""

    def get(self, request, token):
        change = read_email_change_token(token)
        return self.render_page(change[1] if change else None)

    def post(self, request, token):
        change = read_email_change_token(token)
        if change is None:
            return self.render_page(None)
        change_email(*change)
        messages.success(
            request,
            gettext('E-mail trocado. Use o novo para entrar.'),
        )
        return redirect('login')

    def render_page(self, email):
        return render(
            self.request, 'accounts/email_confirm.html', {'email': email}
        )


class ProfileEditView(TeacherRequiredMixin, View):
    def get(self, request):
        return self.render_forms(
            PersonForm(instance=request.user),
            TeacherProfileForm(instance=self.teacher),
        )

    def post(self, request):
        person_form = PersonForm(
            request.POST, request.FILES, instance=request.user
        )
        profile_form = TeacherProfileForm(request.POST, instance=self.teacher)
        # Valida os dois para mostrar todos os erros de uma vez.
        if not all([person_form.is_valid(), profile_form.is_valid()]):
            return self.render_forms(person_form, profile_form)
        with transaction.atomic():
            person_form.save()
            profile_form.save()
        messages.success(request, gettext('Perfil salvo.'))
        return redirect('profile_edit')

    def render_forms(self, person_form, profile_form):
        return render(
            self.request,
            'accounts/profile_edit.html',
            {
                'person_form': person_form,
                'accepts_students': self.teacher.accepts_students,
                'profile_form': profile_form,
                'teacher': self.teacher,
            },
        )


class StudentLinkMixin(TeacherRequiredMixin):
    """Limita os vínculos ao professor logado."""

    def get_links(self):
        return TeacherStudent.objects.for_teacher(self.teacher).select_related(
            'teacher__user',
            'student__user',
            'modality',
            'service_mode',
            'interest_plan',
        )

    def get_link(self, **filters):
        return get_object_or_404(
            self.get_links(), pk=self.kwargs['pk'], **filters
        )


class StudentSearchView(TeacherRequiredMixin, RecordSearchView):
    """Alunos do professor, para a janela de pesquisa."""

    def get_records(self):
        return TeacherStudent.objects.active_for(self.teacher)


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
            user.phone_display,
            link.service_display,
        )

    def get_context_data(self, **kwargs):
        links = self.get_links()
        return super().get_context_data(
            query=self.query,
            page_extra=urlencode({'q': self.query}),
            requests=links.pending_requests().order_by('pk'),
            rejected_count=links.rejected_requests().count(),
            ended_count=links.filter(status=LinkStatus.ENDED).count(),
            invites=links.unaccepted_invites().order_by('pk'),
            **kwargs,
        )


class StudentCreateView(TeacherRequiredMixin, SignupCleanupMixin, CreateView):
    """Aluno novo já sai aprovado; quem já tem conta recebe um convite."""

    form_class = StudentCreateForm
    template_name = 'accounts/student_form.html'

    def get_form_kwargs(self):
        return {**super().get_form_kwargs(), 'teacher': self.teacher}

    def get_context_data(self, **kwargs):
        return super().get_context_data(
            accepts_students=self.teacher.accepts_students,
            **kwargs,
        )

    def form_valid(self, form):
        with transaction.atomic():
            link = form.save()
            if form.existing_user:
                invite_student(link, self.request)
                text = gettext(
                    'Esta pessoa já tem conta. O convite foi enviado.'
                )
            else:
                approve_student(link, self.request)
                text = gettext(
                    'Aluno cadastrado. O link para criar a senha foi enviado.'
                )
        messages.success(self.request, text)
        return redirect('students')


class InviteAnswerView(LoginRequiredMixin, View):
    """O aluno aceita ou recusa o convite de um professor."""

    def get_link(self, pk):
        return get_object_or_404(
            TeacherStudent.objects.filter(
                student__user=self.request.user
            ).open_invites(),
            pk=pk,
        )

    def get(self, request, pk):
        return self.render_rejection(self.get_link(pk), InviteRejectionForm())

    def render_rejection(self, link, form):
        return render(
            self.request,
            'accounts/invite_reject.html',
            {'link': link, 'form': form},
        )

    def post(self, request, pk):
        link = self.get_link(pk)
        answer = request.POST.get('answer')
        if answer not in ('accept', 'reject'):
            raise Http404
        accepted = answer == 'accept'
        form = InviteRejectionForm(request.POST)
        if not form.is_valid():
            return self.render_rejection(link, form)
        answer_invite(link, accepted, form.cleaned_data['reason'])
        messages.success(
            request,
            gettext('%(teacher)s agora é seu professor.')
            % {'teacher': link.teacher}
            if accepted
            else gettext('Convite recusado.'),
        )
        return redirect('dashboard')


class MyTeachersView(StudentRequiredMixin, ListView):
    template_name = 'accounts/my_teachers.html'
    context_object_name = 'links'

    def get_queryset(self):
        links = TeacherStudent.objects.for_student(
            self.student
        ).select_related('teacher__user', 'modality', 'service_mode')
        self.invites = links.open_invites()
        return links.exclude(
            pk__in=links.unaccepted_invites().values('pk')
        ).order_by('teacher__user__name', 'pk')

    def get_context_data(self, **kwargs):
        return super().get_context_data(invites=self.invites, **kwargs)


class TeacherLinkMixin(LoginRequiredMixin):
    """Professores que a pessoa logada ainda pode pedir."""

    def get_teachers(self):
        links = TeacherStudent.objects.filter(
            student__user=self.request.user
        )
        taken = [
            link.teacher_id
            for link in links
            if not link.can_be_requested_again
        ]
        return (
            TeacherProfile.objects.open_to_students()
            .exclude(pk__in=taken)
            .exclude(user=self.request.user)
        )


class TeacherCardsMixin:
    """Cartões de professores, com pesquisa (includes/teacher_cards.html)."""

    context_object_name = 'teachers'
    paginate_by = 20

    def get_queryset(self):
        self.query = self.request.GET.get('q', '').strip()
        active = {'is_active': True}
        teachers = self.get_teachers().prefetch_related(
            Prefetch(
                'modalities',
                Modality.objects.filter(**active),
                to_attr='active_modalities',
            ),
            Prefetch(
                'service_modes',
                ServiceMode.objects.filter(**active),
                to_attr='active_service_modes',
            ),
        )
        return sorted(
            (
                teacher
                for teacher in teachers
                if matches(
                    self.query,
                    teacher.user.name,
                    teacher.headline,
                    teacher.city_display,
                    *map(str, teacher.active_modalities),
                    *map(str, teacher.active_service_modes),
                )
            ),
            key=lambda teacher: (fold_text(teacher.user.name), teacher.pk),
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(
            query=self.query,
            page_extra=urlencode({'q': self.query}) if self.query else '',
            **kwargs,
        )
        for teacher in context['teachers']:
            teacher.page_url = build_tenant_url(
                self.request, teacher.subdomain
            )
            teacher.choose_url = self.get_choose_url(teacher)
        return context


class TeacherLinkChoiceView(TeacherCardsMixin, TeacherLinkMixin, ListView):
    template_name = 'accounts/teacher_link_choice.html'

    def get_choose_url(self, teacher):
        return reverse('teacher_link_request', args=[teacher.pk])


class TeacherLinkRequestView(TeacherLinkMixin, FormView):
    form_class = TeacherLinkForm
    template_name = 'accounts/teacher_link_request.html'
    success_url = reverse_lazy('dashboard')

    def get_form_kwargs(self):
        self.teacher = get_object_or_404(
            self.get_teachers(), pk=self.kwargs['pk']
        )
        self.student = getattr(self.request.user, 'student_profile', None)
        return {
            **super().get_form_kwargs(),
            'teacher': self.teacher,
            'student': self.student,
        }

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        return {**context, 'teacher': self.teacher}

    def form_valid(self, form):
        data = form.cleaned_data
        with transaction.atomic():
            student = self.student or StudentProfile.objects.create(
                user=self.request.user, birth_date=data['birth_date']
            )
            request_teacher(
                student,
                self.teacher,
                data['modality'],
                data['service_mode'],
                data.get('plan'),
            )
        messages.success(
            self.request,
            gettext('Pedido enviado. Aguarde a resposta de %(teacher)s.')
            % {'teacher': self.teacher},
        )
        return super().form_valid(form)


class LinkEndView(View):
    """Confirmação de encerramento, igual para professor e aluno."""

    def get(self, request, pk):
        link = self.get_active_link()
        return render(
            request,
            'accounts/link_end.html',
            {
                'person': link.student if self.is_teacher else link.teacher,
                'is_teacher': self.is_teacher,
                'cancel_url': self.get_cancel_url(),
            },
        )

    def post(self, request, pk):
        end_link(self.get_active_link(), request.user)
        messages.success(request, gettext('Vínculo encerrado.'))
        return redirect(self.success_url)


class MyTeacherEndView(StudentRequiredMixin, LinkEndView):
    is_teacher = False
    success_url = 'my_teachers'

    def get_active_link(self):
        return get_object_or_404(
            TeacherStudent.objects.for_student(self.student),
            pk=self.kwargs['pk'],
            status=LinkStatus.APPROVED,
        )

    def get_cancel_url(self):
        return reverse('my_teachers')


class StudentEndView(StudentLinkMixin, LinkEndView):
    is_teacher = True
    success_url = 'students'

    def get_active_link(self):
        return self.get_link(status=LinkStatus.APPROVED)

    def get_cancel_url(self):
        return reverse('student_detail', args=[self.kwargs['pk']])


class StudentEndedListView(StudentLinkMixin, ListView):
    """Encerrado o vínculo, ficam só o nome e as cobranças."""

    template_name = 'accounts/student_ended_list.html'
    context_object_name = 'links'
    paginate_by = 20

    def get_queryset(self):
        return (
            self.get_links()
            .filter(status=LinkStatus.ENDED)
            .order_by('student__user__name', 'pk')
        )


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
        sessions = WorkoutSession.objects.for_teacher(self.teacher).filter(
            link=self.object
        )[:3]
        for session in sessions:
            session.url = reverse(
                'student_session', args=[self.object.pk, session.pk]
            )
        shared_sessions = []
        if self.object.status == LinkStatus.APPROVED:
            shared_sessions = WorkoutSession.objects.filter(
                shares__link=self.object
            )[:3]
        for session in shared_sessions:
            session.url = reverse(
                'student_shared_session', args=[self.object.pk, session.pk]
            )
        return super().get_context_data(
            workouts=self.object.workouts.order_by('-start_date'),
            sessions=sessions,
            shared_sessions=shared_sessions,
            lesson_minutes=get_lesson_minutes(self.object),
            billing_plan=get_plan(self.object),
            **kwargs,
        )


class StudentApproveView(StudentLinkMixin, View):
    http_method_names = ['post']

    def post(self, request, pk):
        link = self.get_link()
        if link.can_be_approved:
            approve_student(link, request)
            messages.success(
                request,
                gettext('%(student)s aprovado. O e-mail foi enviado.')
                % {'student': link.student},
            )
            # Logo depois de aprovar, o professor registra o combinado.
            return redirect('billing_plan', pk=link.pk)
        messages.info(request, gettext('Este pedido já foi respondido.'))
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
                gettext(
                    'Pedido de %(student)s recusado. O e-mail foi enviado.'
                )
                % {'student': link.student},
            )
        else:
            messages.info(
                self.request,
                gettext('Este pedido já foi respondido.'),
            )
        return super().form_valid(form)


class StudentResendLinkView(StudentLinkMixin, View):
    http_method_names = ['post']

    def post(self, request, pk):
        link = self.get_link(status=LinkStatus.APPROVED)
        if link.student.user.has_access:
            messages.info(request, gettext('Este aluno já tem acesso.'))
        else:
            send_student_approved_email(link, request)
            messages.success(request, gettext('Link enviado novamente.'))
        return redirect('student_detail', pk=pk)


class TeacherChoiceView(TeacherCardsMixin, ListView):
    """Quem ainda não entrou escolhe o professor e já se cadastra com ele."""

    template_name = 'accounts/teacher_choice.html'

    def get_teachers(self):
        return TeacherProfile.objects.open_to_students()

    def get_choose_url(self, teacher):
        return build_tenant_url(
            self.request, teacher.subdomain, 'student_signup'
        )


class TenantPageMixin:
    """Tela pública do subdomínio; só abre para professor aprovado."""

    def setup(self, request, *args, **kwargs):
        super().setup(request, *args, **kwargs)
        self.teacher = get_object_or_404(
            TeacherProfile.objects.published(), subdomain=request.subdomain
        )

    def get_context_data(self, **kwargs):
        # Cores, capa e logo; vazio mantém o visual do Lia.
        return super().get_context_data(
            page_theme=getattr(self.teacher, 'page_theme', None), **kwargs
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
        educations = self.object.educations.all()
        return super().get_context_data(
            modalities=self.object.modalities.filter(is_active=True),
            service_modes=self.object.service_modes.filter(is_active=True),
            gyms=self.object.gyms.filter(status=ApprovalStatus.APPROVED),
            described_modalities=self.object.teacher_modalities.filter(
                modality__is_active=True
            )
            .exclude(description='', differential='')
            .select_related('modality'),
            educations=educations,
            about_filled=bool(
                self.object.bio or self.object.extra_info or educations
            ),
            work_steps=self.object.work_steps.all(),
            photos=self.object.page_photos.all(),
            videos=self.object.page_videos.all(),
            plans=self.object.plans.all(),
            schedule=[
                (day, list(periods))
                for day, periods in groupby(
                    self.object.working_hours.all(),
                    key=lambda period: period.get_weekday_display(),
                )
            ],
            social_links=links,
            **kwargs,
        )


class StudentSignupView(
    TenantPageMixin,
    SignupCleanupMixin,
    FieldCheckMixin,
    CaptchaMixin,
    CreateView,
):
    """Cadastro do aluno, já ligado ao professor do endereço."""

    form_class = StudentSignupForm
    template_name = 'accounts/student_signup.html'
    success_url = reverse_lazy('student_signup_done')

    def get_form_kwargs(self):
        return {**super().get_form_kwargs(), 'teacher': self.teacher}

    def get_context_data(self, **kwargs):
        return super().get_context_data(
            teacher=self.teacher,
            accepts_students=self.teacher.accepts_students,
            login_url=build_site_url(self.request, 'login'),
            teacher_choice_url=build_site_url(self.request, 'teacher_choice'),
            **kwargs,
        )

    def form_valid(self, form):
        response = super().form_valid(form)
        notify_request(self.object.student_profile.teacher_links.get())
        return response


class StudentSignupDoneView(TenantPageMixin, TemplateView):
    template_name = 'accounts/student_signup_done.html'

    def get_context_data(self, **kwargs):
        return super().get_context_data(teacher=self.teacher, **kwargs)
