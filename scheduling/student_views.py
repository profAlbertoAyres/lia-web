"""Agenda do aluno."""
import datetime

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.http import HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse_lazy
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.utils.translation import gettext
from django.views.generic import FormView, ListView, TemplateView, View

from accounts.models import LinkStatus, TeacherStudent
from billing.services import check_can_schedule
from core.mixins import StudentRequiredMixin

from .forms import FixedRequestForm
from .models import FixedLesson, Lesson, LessonStatus, RequestStatus
from .services import (
    STUDENT_DAYS_AHEAD,
    add_fixed_lessons,
    cancel_lesson,
    create_fixed_lessons,
    get_free_slots,
    request_lesson,
)
from .views import read_date


def get_schedule_block(link):
    """Motivo para o aluno não poder pedir aula; vazio se puder."""
    try:
        check_can_schedule(link)
    except ValidationError as error:
        return error.message
    return ''


class StudentScheduleMixin(StudentRequiredMixin):
    def get_lessons(self):
        return Lesson.objects.for_student(self.student).select_related(
            'link__teacher__user', 'link__student__user'
        )

    def get_links(self):
        return (
            TeacherStudent.objects.for_student(self.student)
            .filter(status=LinkStatus.APPROVED)
            .select_related('teacher__user', 'student__user')
            .order_by('teacher__user__name', 'pk')
        )

    def get_link(self):
        return get_object_or_404(self.get_links(), pk=self.kwargs['link_pk'])


class MyScheduleView(StudentScheduleMixin, TemplateView):
    template_name = 'scheduling/student/schedule.html'

    def get_context_data(self, **kwargs):
        links = list(self.get_links())
        for link in links:
            create_fixed_lessons(link.teacher)
            link.block_reason = get_schedule_block(link)
        return super().get_context_data(
            links=links,
            lessons=self.get_lessons().busy().upcoming()[:20],
            fixed_lessons=FixedLesson.objects.for_student(self.student)
            .filter(
                status__in=[RequestStatus.ACTIVE, RequestStatus.REQUESTED]
            )
            .select_related('link__teacher__user'),
            **kwargs,
        )


class MyLessonHistoryView(StudentScheduleMixin, ListView):
    template_name = 'scheduling/student/history.html'
    context_object_name = 'lessons'
    paginate_by = 20

    def get_queryset(self):
        return (
            self.get_lessons()
            .exclude(
                status=LessonStatus.REQUESTED, starts_at__gt=timezone.now()
            )
            .exclude(
                status=LessonStatus.CONFIRMED, ends_at__gt=timezone.now()
            )
            .order_by('-starts_at', '-pk')
        )


class LessonRequestView(StudentScheduleMixin, TemplateView):
    """Escolha do dia e do horário livre. Também serve para trocar a aula."""

    template_name = 'scheduling/student/request.html'

    def get_replaced(self, link):
        pk = self.request.GET.get('replace')
        if not pk:
            return None
        lesson = get_object_or_404(
            self.get_lessons(), link=link, pk=pk if pk.isdecimal() else 0
        )
        return lesson if lesson.can_student_change else None

    def get_context_data(self, **kwargs):
        link = self.get_link()
        today = timezone.localdate()
        last = today + datetime.timedelta(STUDENT_DAYS_AHEAD)
        date = min(max(read_date(self.request.GET.get('date')), today), last)
        first = max(today, date - datetime.timedelta(days=3))
        replaces = self.get_replaced(link)
        return super().get_context_data(
            link=link,
            date=date,
            days=[
                day
                for day in (first + datetime.timedelta(n) for n in range(7))
                if day <= last
            ],
            previous=max(today, first - datetime.timedelta(days=4))
            if first > today
            else None,
            next=first + datetime.timedelta(days=10)
            if first + datetime.timedelta(days=10) <= last
            else None,
            slots=get_free_slots(link, date, replaces),
            replaces=replaces,
            **kwargs,
        )

    def post(self, request, link_pk):
        link = self.get_link()
        starts_at = self.read_start(request.POST.get('starts_at', ''))
        if starts_at is None:
            return HttpResponseBadRequest()
        try:
            request_lesson(
                link, starts_at, request.user, self.get_replaced(link)
            )
        except ValidationError as error:
            messages.error(request, error.message)
            return redirect(request.get_full_path())
        messages.success(
            request,
            gettext('Pedido enviado. Aguarde a resposta de %(teacher)s.')
            % {'teacher': link.teacher},
        )
        return redirect('my_schedule')

    def read_start(self, text):
        try:
            value = parse_datetime(text)
        except ValueError:
            return None
        return value if value and timezone.is_aware(value) else None


class FixedRequestView(StudentScheduleMixin, FormView):
    form_class = FixedRequestForm
    template_name = 'scheduling/student/fixed_request.html'
    success_url = reverse_lazy('my_schedule')

    def get_initial(self):
        return {'start_date': timezone.localdate()}

    def get_form_kwargs(self):
        self.link = self.get_link()
        return {**super().get_form_kwargs(), 'link': self.link}

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        return {**context, 'link': self.link}

    def form_valid(self, form):
        try:
            add_fixed_lessons(
                self.link,
                form.get_slots(),
                form.cleaned_data['start_date'],
                requested=True,
            )
        except ValidationError as error:
            form.add_error(None, error)
            return self.form_invalid(form)
        messages.success(
            self.request,
            gettext('Pedido enviado. Aguarde a resposta de %(teacher)s.')
            % {'teacher': self.link.teacher},
        )
        return super().form_valid(form)


class MyLessonCancelView(StudentScheduleMixin, View):
    http_method_names = ['post']

    def post(self, request, pk):
        lesson = get_object_or_404(self.get_lessons(), pk=pk)
        if lesson.can_student_change:
            cancel_lesson(lesson, request.user)
            messages.success(request, gettext('Aula cancelada.'))
        else:
            messages.error(
                request,
                gettext(
                    'O prazo para cancelar já passou. Fale com seu professor.'
                ),
            )
        return redirect('my_schedule')
