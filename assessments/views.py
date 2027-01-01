from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils.translation import gettext
from django.views.generic import (
    DeleteView,
    DetailView,
    TemplateView,
    UpdateView,
    View,
)

from accounts.models import LinkStatus, TeacherStudent
from core.mixins import StudentRequiredMixin, TeacherRequiredMixin
from workouts.models import WorkoutSession

from .charts import build_load_chart, build_measure_charts, get_done_exercises
from .forms import AssessmentForm, InterviewForm
from .models import (
    ADULT_AGE,
    Assessment,
    AssessmentAccess,
    AssessmentPhoto,
    HealthConsent,
    Interview,
    has_consent,
)
from .services import (
    delete_assessment,
    give_consent,
    revoke_consent,
    save_assessment,
)


class ProgressMixin:
    """Gráficos de medidas e de carga, iguais para professor e aluno."""

    def get_progress(self, assessments, sessions):
        exercises = list(get_done_exercises(sessions))
        chosen = self.request.GET.get('exercise', '')
        exercise = next(
            (item for item in exercises if str(item.pk) == chosen),
            exercises[0] if exercises else None,
        )
        return {
            'charts': build_measure_charts(assessments),
            'exercises': exercises,
            'exercise': exercise,
            'load_chart': build_load_chart(sessions, exercise)
            if exercise
            else None,
            'session_count': sessions.exclude(finished_at=None).count(),
        }


class StudentLinkMixin(TeacherRequiredMixin):
    """Aluno do professor logado, com vínculo ativo."""

    def dispatch(self, request, *args, **kwargs):
        if self.test_func():
            self.link = get_object_or_404(
                TeacherStudent.objects.for_teacher(
                    self.teacher
                ).select_related('student__user', 'teacher__user'),
                pk=kwargs['link_pk'],
                status=LinkStatus.APPROVED,
            )
        return super().dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        return super().get_context_data(link=self.link, **kwargs)

    def get_home_url(self):
        return reverse('student_assessments', args=[self.link.pk])


class ConsentRequiredMixin(StudentLinkMixin):
    """Sem a autorização do aluno, nada é registrado."""

    def dispatch(self, request, *args, **kwargs):
        if self.test_func():
            link = TeacherStudent.objects.filter(
                pk=kwargs['link_pk'], teacher=self.teacher
            ).first()
            if link and not has_consent(link.student):
                return redirect('student_assessments', link_pk=link.pk)
        return super().dispatch(request, *args, **kwargs)


class StudentAssessmentsView(ProgressMixin, StudentLinkMixin, TemplateView):
    template_name = 'assessments/student_assessments.html'

    def get_context_data(self, **kwargs):
        assessments = Assessment.objects.visible_to(self.link).select_related(
            'link__teacher__user'
        )
        interviews = Interview.objects.visible_to(self.link).select_related(
            'link__teacher__user'
        )
        return super().get_context_data(
            has_consent=has_consent(self.link.student),
            is_minor=self.link.student.age < ADULT_AGE,
            assessments=assessments,
            interview=interviews.filter(link=self.link).first(),
            other_interviews=interviews.exclude(link=self.link),
            **self.get_progress(
                assessments,
                WorkoutSession.objects.for_teacher(self.teacher).filter(
                    link=self.link
                ),
            ),
            **kwargs,
        )


class InterviewUpdateView(ConsentRequiredMixin, UpdateView):
    form_class = InterviewForm
    template_name = 'assessments/interview_form.html'

    def get_object(self):
        return Interview.objects.filter(
            link=self.link
        ).first() or Interview(link=self.link)

    def form_valid(self, form):
        form.save()
        messages.success(self.request, gettext('Entrevista salva.'))
        return redirect(self.get_home_url())


class AssessmentFormView(ConsentRequiredMixin, UpdateView):
    form_class = AssessmentForm
    template_name = 'assessments/assessment_form.html'

    def get_object(self):
        if 'pk' not in self.kwargs:
            last = self.link.assessments.first()
            # A altura quase não muda: já vem com a da última avaliação.
            return Assessment(
                link=self.link, height=last.height if last else None
            )
        return get_object_or_404(self.link.assessments, pk=self.kwargs['pk'])

    def form_valid(self, form):
        save_assessment(form.save(commit=False), form.get_photos())
        messages.success(self.request, gettext('Avaliação salva.'))
        return redirect(self.get_home_url())


class AssessmentDeleteView(ConsentRequiredMixin, DeleteView):
    template_name = 'assessments/assessment_delete.html'
    context_object_name = 'assessment'

    def get_queryset(self):
        return self.link.assessments.all()

    def form_valid(self, form):
        delete_assessment(self.object)
        messages.success(self.request, gettext('Avaliação excluída.'))
        return redirect(self.get_home_url())


class AssessmentDetailView(StudentLinkMixin, DetailView):
    template_name = 'assessments/assessment_detail.html'
    context_object_name = 'assessment'

    def get_queryset(self):
        return Assessment.objects.visible_to(self.link).select_related(
            'link__teacher__user'
        )

    def get_context_data(self, **kwargs):
        return super().get_context_data(
            back_url=self.get_home_url(),
            can_change=self.object.link_id == self.link.pk,
            **kwargs,
        )


class ProgressView(ProgressMixin, StudentRequiredMixin, TemplateView):
    """Evolução do aluno: reúne todos os professores dele."""

    template_name = 'assessments/progress.html'

    def get_context_data(self, **kwargs):
        assessments = Assessment.objects.for_student(
            self.student
        ).select_related('link__teacher__user')
        return super().get_context_data(
            assessments=assessments,
            **self.get_progress(
                assessments, WorkoutSession.objects.for_student(self.student)
            ),
            **kwargs,
        )


class MyAssessmentView(StudentRequiredMixin, DetailView):
    template_name = 'assessments/assessment_detail.html'
    context_object_name = 'assessment'

    def get_queryset(self):
        return Assessment.objects.for_student(self.student).select_related(
            'link__teacher__user'
        )

    def get_context_data(self, **kwargs):
        return super().get_context_data(
            back_url=reverse('progress'), **kwargs
        )


class HealthPrivacyView(StudentRequiredMixin, TemplateView):
    """Autorização dos dados de saúde e quem pode ver o quê."""

    template_name = 'assessments/privacy.html'

    def get_links(self):
        return (
            TeacherStudent.objects.for_student(self.student)
            .filter(status=LinkStatus.APPROVED)
            .select_related('teacher__user', 'assessment_access')
            .order_by('teacher__user__name', 'pk')
        )

    def get_context_data(self, **kwargs):
        return super().get_context_data(
            consent=HealthConsent.objects.filter(student=self.student).first(),
            has_consent=has_consent(self.student),
            is_minor=self.student.age < ADULT_AGE,
            links=self.get_links(),
            **kwargs,
        )

    def post(self, request):
        action = request.POST.get('action')
        if action == 'accept' and self.student.age >= ADULT_AGE:
            give_consent(self.student)
            messages.success(request, gettext('Autorização registrada.'))
        elif action == 'revoke':
            revoke_consent(self.student)
            messages.success(request, gettext('Autorização retirada.'))
        else:
            raise Http404
        return redirect('health_privacy')


class AssessmentAccessView(StudentRequiredMixin, View):
    """Autoriza ou não um professor a ver o que outros avaliaram."""

    http_method_names = ['post']

    def post(self, request, pk):
        link = get_object_or_404(
            TeacherStudent.objects.for_student(self.student),
            pk=pk,
            status=LinkStatus.APPROVED,
        )
        if 'allow' in request.POST:
            AssessmentAccess.objects.get_or_create(link=link)
        else:
            AssessmentAccess.objects.filter(link=link).delete()
        messages.success(request, gettext('Escolha salva.'))
        return redirect('health_privacy')


class AssessmentPhotoView(LoginRequiredMixin, View):
    """Entrega a foto só ao aluno e aos professores autorizados."""

    def get(self, request, pk):
        photo = get_object_or_404(
            AssessmentPhoto.objects.select_related('assessment__link__student'),
            pk=pk,
        )
        if not self.can_see(photo.assessment):
            raise Http404
        response = FileResponse(
            photo.image.open('rb'), content_type='image/jpeg'
        )
        response['Cache-Control'] = 'private, no-store'
        response['X-Content-Type-Options'] = 'nosniff'
        return response

    def can_see(self, assessment):
        user = self.request.user
        student = assessment.link.student
        if student.user_id == user.pk:
            return True
        teacher = getattr(user, 'teacher_profile', None)
        if teacher is None or not teacher.is_approved:
            return False
        link = TeacherStudent.objects.filter(
            teacher=teacher, student=student
        ).first()
        return (
            link is not None
            and Assessment.objects.visible_to(link)
            .filter(pk=assessment.pk)
            .exists()
        )
