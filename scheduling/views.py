"""Agenda do professor."""
import datetime

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.utils.dateparse import parse_date
from django.utils.translation import gettext
from django.utils.translation import gettext_lazy as _
from django.views.generic import DetailView, FormView, TemplateView, View

from accounts.models import LinkStatus, TeacherStudent
from core.mixins import TeacherRequiredMixin

from .forms import (
    FixedLessonForm,
    LessonForm,
    ScheduleSettingsForm,
    StudentDurationForm,
    TimeOffForm,
    WorkingHoursForm,
)
from .models import (
    FixedLesson,
    Lesson,
    LessonStatus,
    RequestStatus,
    StudentDuration,
    get_settings,
)
from .services import (
    add_fixed_lessons,
    answer_fixed_lesson,
    answer_lesson,
    book_lesson,
    cancel_lesson,
    create_fixed_lessons,
    delete_time_off,
    end_fixed_lesson,
    get_lessons_in,
    make_datetime,
    save_time_off,
    set_missed,
)


def read_date(text):
    """Dia do endereço; sem ele ou com valor inválido, hoje."""
    try:
        return parse_date(text or '') or timezone.localdate()
    except ValueError:
        return timezone.localdate()


class TeacherScheduleMixin(TeacherRequiredMixin):
    def get_lessons(self):
        return Lesson.objects.for_teacher(self.teacher).select_related(
            'link__teacher__user', 'link__student__user', 'replaces'
        )

    def get_fixed_lessons(self):
        return FixedLesson.objects.for_teacher(self.teacher).select_related(
            'link__teacher__user', 'link__student__user'
        )


class ScheduleView(TeacherScheduleMixin, TemplateView):
    """Semana no computador; no celular, um dia por vez."""

    template_name = 'scheduling/schedule.html'

    def get_context_data(self, **kwargs):
        date = read_date(self.request.GET.get('date'))
        monday = date - datetime.timedelta(days=date.weekday())
        sunday = monday + datetime.timedelta(days=6)
        create_fixed_lessons(self.teacher, sunday)
        lessons = list(
            self.get_lessons()
            .filter(starts_at__date__range=(monday, sunday))
            .exclude(
                status__in=[LessonStatus.REJECTED, LessonStatus.CANCELLED]
            )
        )
        days_off = list(
            self.teacher.time_off.filter(
                start_date__lte=sunday, end_date__gte=monday
            )
        )
        days = [
            {
                'date': day,
                'is_selected': day == date,
                'is_today': day == timezone.localdate(),
                'lessons': [
                    lesson
                    for lesson in lessons
                    if timezone.localdate(lesson.starts_at) == day
                ],
                'day_off': next(
                    (
                        off
                        for off in days_off
                        if off.start_date <= day <= off.end_date
                    ),
                    None,
                ),
            }
            for day in (monday + datetime.timedelta(n) for n in range(7))
        ]
        return super().get_context_data(
            days=days,
            selected=days[date.weekday()],
            previous=date - datetime.timedelta(days=7),
            next=date + datetime.timedelta(days=7),
            requests=self.get_lessons().filter(
                status=LessonStatus.REQUESTED, starts_at__gt=timezone.now()
            ),
            fixed_requests=self.get_fixed_lessons().filter(
                status=RequestStatus.REQUESTED
            ),
            has_hours=self.teacher.working_hours.exists(),
            **kwargs,
        )


class LessonDetailView(TeacherScheduleMixin, DetailView):
    template_name = 'scheduling/lesson_detail.html'
    context_object_name = 'lesson'

    def get_queryset(self):
        return self.get_lessons()


class LessonActionView(TeacherScheduleMixin, View):
    """Confirma, recusa, cancela ou marca falta."""

    http_method_names = ['post']

    def post(self, request, pk, action):
        lesson = get_object_or_404(self.get_lessons(), pk=pk)
        try:
            text = self.run(lesson, action)
        except ValidationError as error:
            messages.error(request, error.message)
        else:
            messages.success(request, text)
        return redirect('lesson_detail', pk=pk)

    def run(self, lesson, action):
        user = self.request.user
        if action in ('confirm', 'reject'):
            answer_lesson(lesson, action == 'confirm', user)
            return (
                gettext(
                    'Aula confirmada.'
                ) if action == 'confirm' else gettext(
                    'Aula recusada.'
                )
            )
        if action == 'cancel':
            if lesson.status != LessonStatus.CONFIRMED:
                raise ValidationError(
                    gettext('Esta aula não pode ser cancelada.')
                )
            cancel_lesson(lesson, user, 'is_charged' in self.request.POST)
            return gettext('Aula cancelada.')
        if action == 'missed':
            if lesson.status != LessonStatus.CONFIRMED or not lesson.is_past:
                raise ValidationError(
                    gettext('A falta é marcada depois da aula.')
                )
            set_missed(lesson, True, user)
            return gettext('Falta marcada.')
        if action == 'attended':
            if lesson.status != LessonStatus.MISSED:
                raise ValidationError(gettext('Esta aula não está com falta.'))
            set_missed(lesson, False, user)
            return gettext('Falta desfeita.')
        raise Http404


class TeacherFormMixin(TeacherScheduleMixin):
    """Formulário com o professor logado e erro da regra no topo."""

    success_url = reverse_lazy('schedule')

    def get_form_kwargs(self):
        return {**super().get_form_kwargs(), 'teacher': self.teacher}

    def form_valid(self, form):
        try:
            self.save(form)
        except ValidationError as error:
            form.add_error(None, error)
            return self.form_invalid(form)
        messages.success(self.request, self.success_message)
        return super().form_valid(form)


class LessonCreateView(TeacherFormMixin, FormView):
    form_class = LessonForm
    template_name = 'scheduling/lesson_form.html'
    success_message = _('Aula marcada.')

    def get_initial(self):
        return {
            'link': self.request.GET.get('link'),
            'date': read_date(self.request.GET.get('date')),
        }

    def save(self, form):
        data = form.cleaned_data
        starts_at = make_datetime(data['date'], data['time'])
        book_lesson(data['link'], starts_at, self.request.user)
        self.success_url = f'{reverse("schedule")}?date={data["date"]}'


class FixedLessonCreateView(TeacherFormMixin, FormView):
    form_class = FixedLessonForm
    template_name = 'scheduling/fixed_lesson_form.html'
    success_message = _('Horário fixo criado.')

    def get_initial(self):
        return {
            'link': self.request.GET.get('link'),
            'start_date': timezone.localdate(),
        }

    def save(self, form):
        data = form.cleaned_data
        add_fixed_lessons(data['link'], form.get_slots(), data['start_date'])


class FixedLessonActionView(TeacherScheduleMixin, View):
    http_method_names = ['post']

    def post(self, request, pk, action):
        fixed = get_object_or_404(self.get_fixed_lessons(), pk=pk)
        if action in ('confirm', 'reject'):
            try:
                answer_fixed_lesson(fixed, action == 'confirm')
            except ValidationError as error:
                messages.error(request, error.message)
            else:
                messages.success(request, gettext('Pedido respondido.'))
            return redirect('schedule')
        if action != 'end':
            raise Http404
        if fixed.status == RequestStatus.ACTIVE:
            end_fixed_lesson(fixed, request.user)
            messages.success(
                request,
                gettext(
                    'Horário encerrado. As próximas aulas saíram da agenda.'
                ),
            )
        return redirect('schedule_settings')


class ScheduleSettingsView(TeacherScheduleMixin, TemplateView):
    """Regras, semana padrão, dias sem atendimento e horários fixos."""

    template_name = 'scheduling/settings.html'

    def post(self, request):
        form = self.build_form(request.POST)
        if not form.is_valid():
            return self.render_to_response(self.get_context_data(form=form))
        form.save()
        messages.success(request, gettext('Regras da agenda salvas.'))
        return redirect('schedule_settings')

    def build_form(self, data=None):
        return ScheduleSettingsForm(data, instance=get_settings(self.teacher))

    def get_context_data(self, **kwargs):
        kwargs.setdefault('form', self.build_form())
        return super().get_context_data(
            hours=self.teacher.working_hours.all(),
            days_off=self.teacher.time_off.filter(
                end_date__gte=timezone.localdate()
            ),
            fixed_lessons=self.get_fixed_lessons().filter(
                status=RequestStatus.ACTIVE
            ),
            **kwargs,
        )


class WorkingHoursCreateView(TeacherFormMixin, FormView):
    form_class = WorkingHoursForm
    template_name = 'scheduling/working_hours_form.html'
    success_url = reverse_lazy('schedule_settings')
    success_message = _('Horário de atendimento salvo.')

    def save(self, form):
        form.save()


class WorkingHoursDeleteView(TeacherRequiredMixin, View):
    """As aulas já marcadas continuam."""

    http_method_names = ['post']

    def post(self, request, pk):
        get_object_or_404(self.teacher.working_hours, pk=pk).delete()
        messages.success(request, gettext('Horário de atendimento excluído.'))
        return redirect('schedule_settings')


class TimeOffCreateView(TeacherRequiredMixin, View):
    """Se já houver aulas no período, mostra quais antes de cancelar."""

    def get(self, request):
        return self.render_form(TimeOffForm())

    def post(self, request):
        form = TimeOffForm(request.POST)
        form.instance.teacher = self.teacher
        if not form.is_valid():
            return self.render_form(form)
        time_off = form.save(commit=False)
        lessons = list(get_lessons_in(time_off))
        if lessons and 'confirm' not in request.POST:
            return self.render_form(form, lessons)
        save_time_off(time_off, request.user)
        messages.success(request, gettext('Dias sem atendimento salvos.'))
        return redirect('schedule_settings')

    def render_form(self, form, lessons=()):
        return render(
            self.request,
            'scheduling/time_off_form.html',
            {'form': form, 'lessons': lessons},
        )


class TimeOffDeleteView(TeacherRequiredMixin, View):
    http_method_names = ['post']

    def post(self, request, pk):
        delete_time_off(get_object_or_404(self.teacher.time_off, pk=pk))
        messages.success(
            request,
            gettext('O período voltou a ter atendimento.'),
        )
        return redirect('schedule_settings')


class StudentDurationView(TeacherRequiredMixin, FormView):
    """Duração da aula de um aluno específico."""

    form_class = StudentDurationForm
    template_name = 'scheduling/student_duration.html'

    def get_form_kwargs(self):
        self.link = get_object_or_404(
            TeacherStudent.objects.for_teacher(self.teacher).select_related(
                'student__user'
            ),
            pk=self.kwargs['pk'],
            status=LinkStatus.APPROVED,
        )
        instance = StudentDuration.objects.filter(
            link=self.link
        ).first() or StudentDuration(link=self.link)
        return {**super().get_form_kwargs(), 'instance': instance}

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        return {
            **context,
            'link': self.link,
            'default_minutes': get_settings(self.teacher).lesson_minutes,
        }

    def form_valid(self, form):
        form.save()
        messages.success(
            self.request,
            gettext('Duração salva. Ela vale para as próximas marcações.'),
        )
        return redirect('student_detail', pk=self.link.pk)
